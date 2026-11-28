from dataclasses import replace
import pytest
from callbackbench.callback_slots.service import recall_build_plan,recall_window_pivot
from callbackbench.callback_slots.windows import recall_normalize_alternatives,recall_window_support
from callbackbench.profile import recall_BASE_CAPACITY

recall_ALL_SPANS = tuple(range(1,25))


def _offers(session, alternatives=recall_ALL_SPANS):
    return session.options(alternatives)


def test_alternative_spans_must_be_whole_and_in_envelope():
    assert recall_normalize_alternatives([24,1,1,23])==(1,23,24)
    assert recall_normalize_alternatives([])==()
    for recall_bad in ([0],[25],[-1],[True],[1.5],['24']):
        with pytest.raises(ValueError,match='备选时段跨度'):
            recall_normalize_alternatives(recall_bad)


def test_late_delivery_never_widens_the_support_envelope(session):
    # A record delivered after the training window was sealed cannot enter the fit
    # books, so it must not stretch the historical span support either.
    from callbackbench.consent_wave.service import recall_for_decision
    from callbackbench.reach_signals.service import recall_signal_row
    recall_early = session.replay.fit.booked[0]
    recall_late = replace(recall_early,revision=99,received=session.clock.scored,
                          readings=(recall_early.readings[0],recall_early.readings[1],0.,recall_early.readings[3]))
    recall_replay = recall_for_decision(session.source.rows+(recall_late,),session.clock)
    assert recall_late not in recall_replay.fit.booked
    recall_narrow = recall_window_support(tuple(recall_signal_row(row) for row in session.replay.fit.booked))
    recall_wide = recall_window_support(tuple(recall_signal_row(row) for row in recall_replay.fit.booked))
    assert recall_narrow==recall_wide
    assert recall_narrow.low>0.
    assert session.window_support==recall_narrow


def test_unsupported_alternative_occupies_no_seat_minutes(session):
    # An alternative span outside the sealed historical envelope is never selected,
    # so it cannot reserve seat minutes; the ticket keeps its original span.
    recall_options = _offers(session)
    recall_unsupported = [option for offer in recall_options.values() for option in offer.options if not option.supported]
    assert recall_unsupported
    assert all(offer.selected is None or offer.selected.supported for offer in recall_options.values())
    assert all(option.gap<session.window_support.low or option.gap>session.window_support.high
               for option in recall_unsupported)
    plan = recall_build_plan(session.candidates,recall_BASE_CAPACITY,(),recall_options)
    for placement in plan.queue:
        if placement.rewindowed:
            assert placement.window.selected.supported
        if placement.arranged_gap is not None:
            assert placement.window.selected.supported
        if placement.state!='scheduled':
            assert placement.units==0


def test_one_feasible_alternative_per_ticket(session):
    recall_options = _offers(session)
    for recall_offer in recall_options.values():
        recall_feasible = [option for option in recall_offer.options if option.supported and option.reduction>0]
        if recall_feasible:
            assert recall_offer.selected==min(recall_feasible,key=lambda option:(-option.reduction,option.gap))
        else:
            assert recall_offer.selected is None
        recall_gaps = [option.gap for option in recall_offer.options]
        assert len(recall_gaps)==len(set(recall_gaps))
        assert recall_offer.original_gap not in recall_gaps


def test_reduced_risk_decides_between_high_and_slightly_lower_risk(session):
    # A high-risk ticket whose span cannot improve keeps its original risk; a slightly
    # lower-risk ticket that re-windows well should win the scarce minutes.
    recall_capacity = 40
    recall_base = recall_build_plan(session.candidates,recall_capacity)
    recall_rewindowed = recall_build_plan(session.candidates,recall_capacity,(),_offers(session))
    recall_base_scheduled = {item.candidate.reference for item in recall_base.queue if item.state=='scheduled'}
    recall_rewindowed_scheduled = {item.candidate.reference for item in recall_rewindowed.queue if item.state=='scheduled'}
    assert recall_rewindowed_scheduled!=recall_base_scheduled
    recall_base_risk = sum(item.arranged_prediction for item in recall_base.queue if item.state=='scheduled')
    recall_new_risk = sum(item.arranged_prediction for item in recall_rewindowed.queue if item.state=='scheduled')
    assert recall_new_risk<recall_base_risk


def test_manual_consent_ticket_cannot_be_rewindowed(session):
    recall_manual = next(item for item in session.candidates if item.reasons)
    recall_offer = _offers(session).get(recall_manual.reference)
    assert recall_offer is None
    plan = recall_build_plan([recall_manual],recall_BASE_CAPACITY,(),{})
    assert plan.queue[0].state=='manual'
    assert plan.queue[0].window is None


def test_rewindowed_ticket_is_still_one_reservation(session):
    plan = recall_build_plan(session.candidates,recall_BASE_CAPACITY,(),_offers(session))
    recall_references = [item.candidate.reference for item in plan.queue]
    assert len(recall_references)==len(set(recall_references))
    for item in plan.queue:
        if item.state=='scheduled' and item.window and item.window.selected:
            assert item.units==item.candidate.request
            assert item.arranged_gap==item.window.selected.gap
            assert item.window.state=='eligible'


def test_changed_preview_invalidates_old_rewindow_preview(session):
    # TRAP-54 analog: alternatives are part of the fingerprint, so an old preview
    # cannot be signed once the alternative span set changes.
    recall_plain,_,_ = session.preview(recall_BASE_CAPACITY,(),(1,))
    recall_shifted,_,_ = session.preview(recall_BASE_CAPACITY,(),(2,))
    recall_same,_,_ = session.preview(recall_BASE_CAPACITY,(),(1,1))
    assert recall_plain!=recall_shifted
    assert recall_plain==recall_same


def test_pivot_reports_span_changes_between_previews(session):
    before = recall_build_plan(session.candidates,40)
    after = recall_build_plan(session.candidates,40,(),_offers(session))
    recall_rows = recall_window_pivot(before,after)
    recall_before = {item.candidate.reference: (item.rewindowed,item.arranged_gap) for item in before.queue}
    recall_after = {item.candidate.reference: (item.rewindowed,item.arranged_gap) for item in after.queue}
    recall_expected = {reference for reference in recall_after if recall_before[reference]!=recall_after[reference]}
    assert recall_expected
    assert {row['reference'] for row in recall_rows}==recall_expected
    for row in recall_rows:
        assert row['from_gap']!=row['to_gap']
