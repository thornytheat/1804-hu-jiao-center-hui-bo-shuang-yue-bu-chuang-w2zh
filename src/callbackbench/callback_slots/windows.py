from dataclasses import replace
from .contracts import recall_WindowOffer, recall_WindowOption, recall_WindowSupport
from ..reach_signals.derivations import recall_signal_row
from ..reach_signals.service import recall_support_check
from ..profile import recall_FIELDS

recall_GAP_SPAN = next((float(low),float(high)) for name,_,low,high in recall_FIELDS if name=='callback_gap')


def recall_normalize_alternatives(values):
    """Validate the operator-entered alternative callback spans."""
    recall_low, recall_high = recall_GAP_SPAN
    recall_clean = set()
    for recall_value in values or ():
        if isinstance(recall_value,bool) or not isinstance(recall_value,(int,float)):
            raise ValueError('备选时段跨度须为整数')
        if not float(recall_value).is_integer():
            raise ValueError('备选时段跨度须为整数')
        recall_gap = int(recall_value)
        if not recall_low <= recall_gap <= recall_high:
            raise ValueError(f'备选时段跨度须在 {int(recall_low)} 至 {int(recall_high)} 之间')
        recall_clean.add(recall_gap)
    return tuple(sorted(recall_clean))


def recall_window_support(training):
    """Sealed history envelope for the callback span, learned once from the fit window.

    Rows delivered after the training window has been sealed never reach this call,
    so a late callback record cannot widen the support envelope retroactively.
    """
    recall_sealed = tuple(training)
    if not recall_sealed:
        raise ValueError('训练窗口为空，无法判断备选时段支持')
    recall_gaps = [row.source_values[2] for row in recall_sealed]
    return recall_WindowSupport(float(min(recall_gaps)),float(max(recall_gaps)),len(recall_sealed))


def recall_window_options(candidate, record, model, mapping, geometry, seen_areas, support, alternatives):
    """Score one ticket under every requested alternative callback span.

    Only supported alternatives whose calibrated no-show probability is lower than
    the original span are eligible; one ticket yields at most one selected option.
    """
    recall_alternatives = recall_normalize_alternatives(alternatives)
    recall_readings = tuple(fact['raw'] for fact in candidate.signals)
    recall_options = []
    for recall_gap in recall_alternatives:
        if abs(recall_gap-recall_readings[2]) < 1e-9:
            continue
        recall_variant = recall_signal_row(replace(record,readings=(recall_readings[0],recall_readings[1],float(recall_gap),recall_readings[3])))
        recall_raw = model.predict(recall_variant.number)
        prediction = mapping.apply(recall_raw)
        recall_reasons = list(recall_support_check(recall_variant,geometry,seen_areas).reasons)
        if not support.low <= recall_gap <= support.high:
            recall_reasons.append('OUTSIDE_TRAINING_SUPPORT')
        recall_options.append(recall_WindowOption(float(recall_gap),round(prediction,6),
                              tuple(round(value,6) for value in mapping.band(recall_raw)),
                              round(candidate.prediction-prediction,6),not recall_reasons,
                              tuple(dict.fromkeys(recall_reasons))))
    recall_options.sort(key=lambda option: option.gap)
    recall_feasible = [option for option in recall_options if option.supported and option.reduction > 0]
    recall_selected = min(recall_feasible,key=lambda option: (-option.reduction,option.gap)) if recall_feasible else None
    return recall_WindowOffer(candidate.reference,float(recall_readings[2]),candidate.prediction,
                              candidate.request,tuple(recall_options),recall_selected)


def recall_window_offers(candidates, records, model, mapping, geometry, seen_areas, support, alternatives):
    """Build the re-window offers for every actionable ticket in the batch."""
    recall_alternatives = recall_normalize_alternatives(alternatives)
    if not recall_alternatives:
        return {}
    return {candidate.reference: recall_window_options(candidate,records[candidate.reference],model,mapping,
                                                       geometry,seen_areas,support,recall_alternatives)
            for candidate in candidates if not candidate.reasons}
