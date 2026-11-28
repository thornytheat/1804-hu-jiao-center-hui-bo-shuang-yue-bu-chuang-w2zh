from collections import Counter, defaultdict, deque
from .contracts import recall_Placement, recall_Plan
from ..profile import recall_AREA_NAMES


def recall_arranged_reduction(ticket, windows):
    """Drop in predicted no-show from the callback span that would actually be arranged.

    A ticket with no feasible alternative keeps its original span and therefore
    contributes no reduction; a high-risk ticket that is not re-windowed is still
    likely to miss, so it must not outrank a lower-risk ticket that re-windows well.
    """
    offer = (windows or {}).get(ticket.reference)
    return offer.reduction if offer else 0.


def recall_ranking(items, windows=None):
    """Rotate the service area before taking a second case from the same team.

    With alternative spans on hand, scarce minutes go to the tickets that lose the
    most no-show risk by re-windowing; ties fall back to the original urgency order.
    Without alternatives the original risk-first order is untouched.
    """
    if windows:
        def key(ticket):
            return (bool(ticket.reasons), -round(recall_arranged_reduction(ticket, windows), 12),
                    -ticket.priority, ticket.deadline, ticket.reference)
    else:
        def key(ticket):
            return (bool(ticket.reasons), -ticket.priority, ticket.deadline, ticket.reference)
    recall_ledger = defaultdict(deque)
    for ticket in sorted(items,key=key):
        recall_ledger[ticket.area].append(ticket)
    recall_result = []
    recall_seeds = sorted(recall_ledger,key=lambda area: (key(recall_ledger[area][0]),area))
    while recall_seeds:
        for area in recall_seeds:
            recall_result.append(recall_ledger[area].popleft())
        recall_seeds = [key for key in recall_seeds if recall_ledger[key]]
    return recall_result


def recall_reconcile(placements, budget, quantities):
    recall_booked = sum(recall_item.units for recall_item in placements)
    recall_identifiers = {recall_item.candidate.reference for recall_item in placements}
    if len(recall_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if recall_booked != sum(quantities.values()) or not 0 <= recall_booked <= budget:
        raise ValueError('方案容量不守恒')
    for recall_item in placements:
        if (recall_item.state == 'scheduled') != (recall_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if recall_item.units and recall_item.units != recall_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
        recall_offer = recall_item.window
        if recall_offer is None:
            continue
        if recall_offer.reference != recall_item.candidate.reference:
            raise ValueError('改窗备选与单据不匹配')
        recall_gaps = [recall_option.gap for recall_option in recall_offer.options]
        if len(set(recall_gaps)) != len(recall_gaps):
            raise ValueError('同一单据存在重复备选时段')
        if any(recall_option.gap == recall_offer.original_gap for recall_option in recall_offer.options):
            raise ValueError('备选时段不得与原时段相同')
        recall_selected = recall_offer.selected
        if recall_selected is None:
            continue
        if recall_selected not in recall_offer.options:
            raise ValueError('选中的改窗备选不在试算清单内')
        if not recall_selected.supported or recall_selected.reduction <= 0:
            raise ValueError('不可行的改窗备选不得排入')
        if recall_item.state == 'manual':
            raise ValueError('联系许可待复核的单据不得改窗')
    return recall_Plan(budget, budget-recall_booked, tuple(placements), tuple((area, quantities[area]) for area in recall_AREA_NAMES))
