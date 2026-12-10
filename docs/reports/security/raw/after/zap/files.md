# ZAP Scanning Report

ZAP by [Checkmarx](https://checkmarx.com/).


## Summary of Alerts

| Risk Level | Number of Alerts |
| --- | --- |
| High | 0 |
| Medium | 0 |
| Low | 0 |
| Informational | 2 |




## Insights

| Level | Reason | Site | Description | Statistic |
| --- | --- | --- | --- | --- |
| Low | Warning |  | ZAP errors logged - see the zap.log file for details | 13    |
| Low | Warning |  | ZAP warnings logged - see the zap.log file for details | 10    |
| Info | Informational |  | Percentage of network failures | 23 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of responses with status code 2xx | 63 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of responses with status code 4xx | 36 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type application/json | 28 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type audio/wav | 14 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type image/svg+xml | 14 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type text/css | 14 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type text/html | 14 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with content type text/javascript | 14 % |
| Info | Informational | http://127.0.0.1:8765 | Percentage of endpoints with method GET | 100 % |
| Info | Informational | http://127.0.0.1:8765 | Count of total endpoints | 7    |







## Alerts

| Name | Risk Level | Number of Instances |
| --- | --- | --- |
| Information Disclosure - Suspicious Comments | Informational | 1 |
| Modern Web Application | Informational | 1 |




## Alert Detail



### [ Information Disclosure - Suspicious Comments ](https://www.zaproxy.org/docs/alerts/10027/)



##### Informational (Medium)

### Description

The response appears to contain suspicious comments which may help an attacker.

* URL: http://127.0.0.1:8765/app.js
  * Node Name: `http://127.0.0.1:8765/app.js`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `/B drawer are built from GET /api/v1/systems`
  * Other Info: `The following pattern was used: \bFROM\b and was detected 3 times, the first in likely comment: "// systems: modes, device pickers and the A/B drawer are built from GET /api/v1/systems.", see evidence field for the suspicious comment/snippet.`


Instances: 1

### Solution

Remove all comments that return information that may help an attacker and fix any underlying problems they refer to.

### Reference



#### CWE Id: [ 615 ](https://cwe.mitre.org/data/definitions/615.html)


#### WASC Id: 13

#### Source ID: 3

### [ Modern Web Application ](https://www.zaproxy.org/docs/alerts/10109/)



##### Informational (Medium)

### Description

The application appears to be a modern web application. If you need to explore it automatically then the Client Spider may well be more effective than the standard one.

* URL: http://127.0.0.1:8765/
  * Node Name: `http://127.0.0.1:8765/`
  * Method: `GET`
  * Parameter: ``
  * Attack: ``
  * Evidence: `<script src="/app.js" defer></script>`
  * Other Info: `No links have been found while there are scripts, which is an indication that this is a modern web application.`


Instances: 1

### Solution

This is an informational alert and so no changes are required.

### Reference




#### Source ID: 3


