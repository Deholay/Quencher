<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Test data

Audio files are not kept in git. Put them here (or point the environment variables elsewhere):

| Folder | Contents | Environment variable |
|---|---|---|
| `data/p2/` | P2 offline input WAVs (any sample rate, converted to 48 kHz mono), e.g. `speech_female.wav` | `QUENCHER_P2_SOURCES` |
| `data/p3/` | KCS demo cases: each subfolder holds `01_input_mix_48k.wav`, optionally `03_clean_reference_48k.wav` | `QUENCHER_P3_SOURCES` |

Real folders or symbolic links both work.

Without the real recordings, `python3 scripts/make_synthetic_data.py` writes synthetic test signals here (speech-like tone bursts for P2, a tone bed with keyboard-like clicks for P3). They exercise the pipeline only and say nothing about real-world quality.
