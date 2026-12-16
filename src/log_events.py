from enum import Enum


class LogEvent(Enum):
    UPLOAD_CSV = 'upload_csv'
    PIPELINE_RUN = 'pipeline_run'
    GET_REQUEST_ORIGIN = 'get_request_origin'
    GET_REQUEST_IP = 'get_request_ip'
