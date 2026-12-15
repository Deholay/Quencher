"""技術驗證，非合約交付。Bounded 16k v17 capture, no product latency claim.

Default is software-only simulation. --hardware requires --setup JSON and
an explicitly supplied device plus a new --capture-dir. No implicit recording.
Setup JSON: session_id, operator, wiring_confirmed:true, device, input_channel:1,
output_channel:1, gain, placement_photo, driver, periods_control (all recorded).
Hardware is only enabled after human setup verification; no rights are inferred.
"""
import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import time
import wave

import numpy as np
from item3_rt_host import CallbackHost, DelayLine, FLAGS, V17_MAX_FRAMES, parse_device
from item3_latency_probe import click_train, locate_clicks

NAMES = ('bypass', 'transient_ar_v17')
ENDPOINT = 'scheduled digital source -> processor -> output buffer/DAC -> cable -> ADC/input buffer -> recorded; not live analog input-to-output'


def peak_rss():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        return None


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


class Capture:
    """Finite state machine: input -> flush/drain -> padding -> complete.

    Does not push zero samples to impersonate EOS. Raw callback clocks and
    actual frame counts are preallocated; writes to disk occur after capture.
    """
    def __init__(self, processor, block, input_frames, source=None):
        if processor not in NAMES or block not in (64,128,256):
            raise ValueError('supported processor and 64/128/256 frames required')
        if not 0 < input_frames <= V17_MAX_FRAMES:
            raise ValueError('take must be positive and at most 11 seconds')
        if source is not None:
            source = np.asarray(source)
            if source.dtype != np.float32 or source.shape != (input_frames,) or not np.isfinite(source).all():
                raise ValueError('finite mono float32 source required')
        self.host = CallbackHost(16000,processor)
        self.block, self.input_frames, self.source = block,input_frames,source
        self.tail_length = self.host.pipeline.processor.latency_samples
        self.total = math.ceil((input_frames+self.tail_length)/block)*block
        self.played = np.zeros(self.total,np.float32)
        self.recorded = np.zeros(self.total,np.float32)
        self.accepted_source = np.zeros(input_frames,np.float32)
        self.raw_clocks = np.full((self.total//block,4),np.nan,np.float64)
        self.position = self.accepted = self.drained = self.padding = self.calls = 0
        self.tail = None
        self.error = None

    def step(self, indata, outdata, frames, callback_time=None, status=None):
        outdata.fill(0)
        if self.error or self.position >= self.total:
            raise RuntimeError('capture already terminated')
        try:
            if frames != self.block or indata.shape != (frames,1) or outdata.shape != (frames,1):
                raise ValueError('unexpected callback frame count or mono shape')
            if not np.isfinite(indata).all():
                raise ValueError('nonfinite recorded input')
            for flag in FLAGS:
                if status is not None and bool(getattr(status,flag,False)):
                    self.host.counts[flag]+=1
            row=self.raw_clocks[self.calls]
            row[0]=frames
            for i,key in enumerate(('inputBufferAdcTime','currentTime','outputBufferDacTime'),1):
                if callback_time is not None:
                    row[i]=float(getattr(callback_time,key,np.nan))
            self.calls+=1
            start=self.position
            self.recorded[start:start+frames]=indata[:,0]
            n=min(frames,self.input_frames-self.accepted)
            if n:
                x=(indata[:n,0] if self.source is None else self.source[self.accepted:self.accepted+n])
                self.host.callback(x[:,None],outdata[:n],n)
                self.accepted_source[self.accepted:self.accepted+n]=x
                self.accepted+=n
            if self.accepted==self.input_frames and self.tail is None:
                self.tail=self.host.pipeline.processor.flush()
                if self.tail.shape != (self.tail_length,) or not np.isfinite(self.tail).all():
                    raise RuntimeError('invalid flush output')
            remaining=frames-n
            if remaining and self.tail is not None:
                count=min(remaining,len(self.tail)-self.drained)
                outdata[n:n+count,0]=self.tail[self.drained:self.drained+count].astype(np.float32)
                self.drained+=count
                self.padding+=remaining-count
            self.played[start:start+frames]=outdata[:,0]
            self.position+=frames
            return self.position==self.total
        except Exception as exc:
            outdata.fill(0)
            self.error=str(exc)
            self.host.error=str(exc)
            raise

    def summary(self):
        r=self.host.summary()
        r.update(input_frames=self.input_frames,accepted_input_frames=self.accepted,
                 drain_frames=self.drained,padding_frames=self.padding,
                 recorded_frames=self.position,expected_frames=self.total,
                 missing_output_frames=self.total-self.position,actual_callbacks=self.calls,
                 complete=self.position==self.total and self.error is None,
                 callback_error=self.error,block=self.block,
                 timing_records=len(getattr(self.host.pipeline.processor,'timing',[])),
                 event_records=len(getattr(self.host.pipeline.processor,'events',[])),
                 process_peak_rss_native_units=peak_rss(),
                 peak_rss_note='process lifetime maximum; bytes on macOS, KiB on Linux; not isolated take allocation')
        return r


def simulate_capture(processor,block,delay_samples=256):
    source,_,_=click_train(16000)
    capture=Capture(processor,block,len(source),source)
    # Deliberately unpaced; direct line model omits device scheduling.
    for offset in range(0,capture.total,block):
        capture.step(np.zeros((block,1),np.float32),np.empty((block,1),np.float32),block)
    capture.recorded[:]=DelayLine(delay_samples).push(capture.played)
    return capture


def validate_setup(path,device):
    setup=json.loads(Path(path).read_text())
    for key in ('session_id','operator','gain','placement_photo','driver','periods_control'):
        if not isinstance(setup.get(key),str) or not setup[key].strip():
            raise ValueError('missing setup field: '+key)
    if setup.get('wiring_confirmed') is not True or str(setup.get('device'))!=str(device):
        raise ValueError('setup wiring/device not confirmed')
    if setup.get('input_channel')!=1 or setup.get('output_channel')!=1:
        raise ValueError('first-stage host supports device mono channel 1 only')
    return setup


def hardware_capture(capture,device,setup):
    metadata=dict(setup=setup)
    def load_snapshot():
        result=dict(utc=datetime.now(timezone.utc).isoformat(),load_average=list(os.getloadavg()) if hasattr(os,"getloadavg") else None)
        try:
            import re
            raw=subprocess.check_output(['ps','-axo','pid,ppid,%cpu,comm'],text=True)
            result['processes']=re.sub(
                r'^(\s*\d+\s+\d+\s+\S+\s+)([^\n]*)',
                lambda match: match[1] + match[2].rsplit('/', 1)[-1], raw,
                flags=re.MULTILINE)
        except (OSError, subprocess.SubprocessError) as exc:
            result['unavailable']=str(exc)
        return result
    metadata['load_before']=load_snapshot()
    try:
        import sounddevice as sd
    except ImportError as exc:
        capture.error=str(exc)
        return metadata
    def callback(indata,outdata,frames,callback_time,status):
        try:
            done=capture.step(indata,outdata,frames,callback_time,status)
        except Exception:
            raise sd.CallbackAbort
        if done:
            raise sd.CallbackStop
    metadata.update(sounddevice=sd.__version__,portaudio=list(sd.get_portaudio_version()))
    try:
        sd.check_input_settings(device=parse_device(device),channels=1,dtype='float32',samplerate=16000)
        sd.check_output_settings(device=parse_device(device),channels=1,dtype='float32',samplerate=16000)
        with sd.Stream(samplerate=16000,blocksize=capture.block,device=parse_device(device),
                       channels=1,dtype='float32',latency='low',callback=callback) as stream:
            deadline=time.monotonic()+capture.total/16000+10
            while stream.active and time.monotonic()<deadline:
                time.sleep(.05)
            metadata.update(reported_interface_latency_seconds=list(stream.latency),
                            device=list(stream.device),actual_samplerate=float(stream.samplerate),
                            reported_blocksize=int(stream.blocksize))
            if float(stream.samplerate)!=16000:
                capture.error='unexpected actual sample rate'
            if stream.active:
                capture.error='capture timed out'
                stream.abort()
    except Exception as exc:
        capture.error=capture.error or str(exc)
    if capture.position!=capture.total:
        capture.error=capture.error or 'capture ended early'
    metadata['load_after']=load_snapshot()
    return metadata


def locate_unambiguous(recorded,onsets,template):
    result=locate_clicks(recorded,onsets,template,16000)
    ambiguous=False
    for row,onset in zip(result['clicks'],onsets):
        if row['status']!='DETECTED':continue
        segment=recorded[onset:onset+4000+len(template)].astype(np.float64)
        corr=np.abs(np.correlate(segment,template.astype(np.float64),mode='valid'))
        if np.count_nonzero(corr==np.max(corr))>1:
            row.update(status='AMBIGUOUS_EQUAL_PEAKS',delay_samples=None,delay_ms=None,return_sample=None)
            ambiguous=True
    if ambiguous:
        result.update(status='AMBIGUOUS_EQUAL_PEAKS',median_ms=None,worst_ms=None,
                      detected_clicks=sum(r['status']=='DETECTED' for r in result['clicks']))
    return result


def analyze(capture,mode):
    _,onsets,template=click_train(16000)
    stream=capture.summary()
    source_to_played=locate_unambiguous(capture.played,onsets,template)
    source_to_recorded=locate_unambiguous(capture.recorded,onsets,template)
    diagnostic=[]
    # Diagnostic uses the actual emitted 32-sample waveform, never substitutes
    # for the original-source measurement or changes its validity rules.
    for click in source_to_played['clicks']:
        if click['status']!='DETECTED':
            diagnostic.append({'click':click['click'],'status':'MISSING_PLAYED_REFERENCE'})
            continue
        onset=click['return_sample'];actual=capture.played[onset:onset+32]
        result=locate_clicks(capture.recorded,np.array([onset]),actual,16000)
        diagnostic.append(dict(result['clicks'][0],click=click['click']))
    status=source_to_recorded['status']
    if source_to_played['status']!='COMPLETE':status='INVALID_PLAYED_REFERENCE'
    if not stream['complete'] or any(stream['callback_flags'].values()):status='INVALID_CALLBACK_OR_XRUN'
    return dict(scope='技術驗證，非合約交付',mode=mode,endpoint=ENDPOINT,
                pairing='同機配對，非跨平台重現',status=status,stream=stream,
                source_to_played=source_to_played,source_to_recorded=source_to_recorded,
                played_to_recorded_diagnostic=diagnostic,
                hardware_loopback_ms=({'median':source_to_recorded['median_ms'],'worst':source_to_recorded['worst_ms']}
                                      if mode=='hardware' and status=='COMPLETE' else None),
                product_end_to_end_ms=None,performance_claim='none; no <=30ms acceptance conclusion')


def execution_head():
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).resolve().parent,text=True).strip()


def save_capture(directory,capture,report):
    # Directory is reserved once by the caller; each artifact is exclusive.
    directory=Path(directory)
    arrays=dict(source=capture.accepted_source,played=capture.played,recorded=capture.recorded,
                callback_clocks=capture.raw_clocks[:capture.calls])
    report['array_sha256']={k:digest(v) for k,v in arrays.items()}
    report['capture_lengths']={k:len(v) for k,v in arrays.items()}
    report['file_sha256']={}
    for name,array in arrays.items():
        path=directory/(name+'.npy')
        with path.open('xb') as f:np.save(f,array,allow_pickle=False)
        report['file_sha256'][path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
        if name!='callback_clocks':
            # WAV is convenience PCM32 only when representable; no silent clip.
            if np.max(np.abs(array),initial=0)<1:
                encoded=np.rint(array.astype(np.float64)*2147483648)
                if np.all((encoded>=-2147483648)&(encoded<=2147483647)):
                    wav=directory/(name+'.wav')
                    with wav.open('xb') as f:
                        with wave.open(f,'wb') as w:
                            w.setparams((1,4,16000,0,'NONE','not compressed'))
                            w.writeframes(encoded.astype('<i4').tobytes())
                    report['file_sha256'][wav.name]=hashlib.sha256(wav.read_bytes()).hexdigest()
                else:report.setdefault('wav_omissions',[]).append(name)
            else:report.setdefault('wav_omissions',[]).append(name)
    report['wav_encoding']='mono 16k PCM32, round(float64(float32)*2^31); no normalization; unrepresentable WAV omitted, authoritative NPY retained'
    report['execution_head']=execution_head()
    report['code_sha256']={name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                           for name in ('item3_transient_v17.py','item3_transient.py','item3_rt_host.py','item3_v17_latency_probe.py')}
    import platform,sys
    report['environment']=dict(os=platform.platform(),python=sys.version,numpy=np.__version__,arch=platform.machine())
    with (directory/'report.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)


def live_capture(args):
    if args.fs!=16000 or args.capture_dir is None or args.setup is None or args.device is None:
        raise ValueError('v17 live requires 16k, explicit device, setup and new capture-dir')
    if not np.isfinite(args.seconds) or not 0<args.seconds<=11:
        raise ValueError('v17 live take must be at most 11 seconds')
    setup=validate_setup(args.setup,args.device)
    cap=Capture('transient_ar_v17',args.block,round(args.seconds*16000))
    args.capture_dir.mkdir(parents=True,exist_ok=False)
    metadata=hardware_capture(cap,args.device,setup)
    report=dict(scope='技術驗證，非合約交付',mode='live-hardware',stream=cap.summary(),
                hardware=metadata,endpoint='live device input -> v17 -> device output; no synchronous reference recorded',
                product_end_to_end_ms=None)
    save_capture(args.capture_dir,cap,report)
    if cap.error or any(cap.host.counts.values()):raise RuntimeError('invalid take; raw capture retained')
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--processor',choices=NAMES,required=True)
    ap.add_argument('--block',type=int,choices=(64,128,256),required=True)
    ap.add_argument('--hardware',action='store_true')
    ap.add_argument('--device');ap.add_argument('--setup',type=Path)
    ap.add_argument('--capture-dir',type=Path,required=True)
    a=ap.parse_args()
    if a.hardware and (a.device is None or a.setup is None):ap.error('hardware requires device and setup')
    setup=validate_setup(a.setup,a.device) if a.hardware else None
    a.capture_dir.mkdir(parents=True,exist_ok=False)
    if a.hardware:
        source,_,_=click_train(16000);cap=Capture(a.processor,a.block,len(source),source)
        hardware=hardware_capture(cap,a.device,setup)
    else:
        cap=simulate_capture(a.processor,a.block);hardware=None
    report=analyze(cap,'hardware' if a.hardware else 'simulation')
    report['hardware']=hardware
    save_capture(a.capture_dir,cap,report)
    print(json.dumps({'status':report['status'],'capture_dir':str(a.capture_dir)},ensure_ascii=False))
    if report['status']!='COMPLETE':raise SystemExit(2)


if __name__=='__main__':main()
