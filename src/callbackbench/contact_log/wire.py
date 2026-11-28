import csv
import io
import json
from hashlib import sha256
from .contracts import recall_Export


def recall_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def recall_fingerprint(payload):
    return sha256(recall_canonical_json(payload).encode()).hexdigest()


def recall_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def recall_export_plan(plan, reference):
    recall_buffer = io.StringIO(newline='')
    recall_writer = csv.writer(recall_buffer,lineterminator='\r\n')
    recall_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution',
                            'original_gap','arranged_gap','arranged_prediction','window_reduction'])
    for recall_entry in plan.queue:
        recall_item = recall_entry.candidate
        recall_writer.writerow([recall_cell(recall_item.reference),recall_cell(recall_item.area),recall_item.prediction,*recall_item.band,recall_item.source_revision,
                         recall_entry.state,recall_entry.units,'|'.join(recall_entry.resolution),
                         '' if recall_entry.window is None else recall_entry.window.original_gap,
                         '' if recall_entry.arranged_gap is None else recall_entry.arranged_gap,
                         recall_entry.arranged_prediction,
                         recall_entry.window.selected.reduction if recall_entry.rewindowed else ''])
    recall_contents = recall_buffer.getvalue().encode('utf-8-sig')
    return recall_Export(recall_contents,'callbackbench-'+reference[:12]+'.csv',sha256(recall_contents).hexdigest(),len(plan.queue))
