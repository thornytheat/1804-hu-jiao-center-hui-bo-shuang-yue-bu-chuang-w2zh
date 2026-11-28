from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import recall_CLASSIFICATION, recall_BASE_CAPACITY
from .callback_order.service import recall_reconcile_delivery
from .consent_wave.contracts import recall_Clock
from .consent_wave.service import recall_for_decision, recall_revision_chain, recall_embargo_audit, recall_clock_diagnostics, recall_cutoff_comparison
from .reach_signals.service import recall_learn_geometry, recall_signal_row, recall_support_check, recall_perturbation_paths, recall_feature_quality, recall_summarize_feature_flags
from .miss_bayes.service import recall_fit, recall_paired, recall_local_sensitivity, recall_measurement_uncertainty, recall_grouped_fit_effects, recall_attribution_breakdown, recall_scored_revisions, recall_low_high_accounts
from .slot_calibration.service import recall_calibrate, recall_evaluate, recall_benchmark, recall_audit_residuals, recall_reliability_points, recall_choose_operating_threshold
from .team_mix.service import recall_watch, recall_conditional_population, recall_isolate_mix, recall_paired_historical_reasons, recall_observable_shift_alerts
from .callback_slots.service import (recall_build_plan, recall_judge, recall_affected, recall_reserve_sensitivity,
                                     recall_availability_impact, recall_offer_support, recall_offers, recall_window_pivot)
from .callback_slots.windows import recall_normalize_alternatives
from .contact_log.service import recall_fingerprint

recall_DATA = Path(__file__).resolve().parents[2]/'sample_data'
recall_DEFAULT_INPUT = recall_DATA/'callbackbench-business-export.csv'
recall_DEFAULT_CLOCK = recall_DATA/'decision-window.json'


class Session:
    def __init__(self, source=recall_DEFAULT_INPUT, specification=recall_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = recall_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = recall_reconcile_delivery(payload)
        self.replay = recall_for_decision(self.source.rows,self.clock)
        recall_training = tuple(recall_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(recall_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(recall_signal_row(row) for row in self.replay.audit.booked)
        self.training = recall_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:recall_signal_row(row) for row in self.replay.live}
        self.geometry = recall_learn_geometry(recall_training)
        self.model = recall_fit(recall_training)
        self.calibration = recall_calibrate(recall_paired(self.model,cal_rows),recall_CLASSIFICATION)
        baseline = recall_benchmark([row.target for row in recall_training if not row.censored],recall_CLASSIFICATION)
        self.validation = recall_evaluate(recall_paired(self.model,audit_rows),self.calibration,baseline,recall_CLASSIFICATION)
        self.shift = recall_watch(recall_training,tuple(self.live_signals.values()),self.geometry)
        self.seen_areas = {row.area for row in recall_training}
        self.candidates = tuple(recall_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      recall_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    self.seen_areas),self.model)
                                for ticket in self.replay.live)
        self.window_support = recall_offer_support(recall_training)
        self.window_cache = {}
        self.data_key = recall_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'callbackbench-1'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':recall_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = recall_paired(self.model,self.audit)
        return {'timeline':recall_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':recall_feature_quality(self.training,self.geometry),
                'training_residuals':recall_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':recall_low_high_accounts(self.model,incoming),
                'shift_alerts':recall_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':recall_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':recall_audit_residuals(evaluation,self.calibration),
                'reliability':recall_reliability_points(evaluation,self.calibration),
                'operating_threshold':recall_choose_operating_threshold(recall_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':recall_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':recall_scored_revisions(self.model,self.audit),
                'conditional_drift':recall_conditional_population(self.shift,self.training,incoming),
                'composition':recall_isolate_mix(self.training,incoming),
                'capacity_sensitivity':recall_reserve_sensitivity(self.candidates,recall_BASE_CAPACITY,(),self.options()),
                'area_impact':recall_availability_impact(self.candidates,recall_BASE_CAPACITY,self.options())}

    def options(self, alternatives=()):
        """Score every requested alternative span once per session, keyed for reuse."""
        recall_alternatives = recall_normalize_alternatives(alternatives)
        if not recall_alternatives:
            return {}
        if recall_alternatives not in self.window_cache:
            self.window_cache[recall_alternatives] = recall_offers(self.candidates,self.by_reference,self.model,
                                                                   self.calibration,self.geometry,self.seen_areas,
                                                                   self.window_support,recall_alternatives)
        return self.window_cache[recall_alternatives]

    def preview(self, capacity=recall_BASE_CAPACITY, unavailable=(), alternatives=()):
        recall_alternatives = recall_normalize_alternatives(alternatives)
        windows = self.options(recall_alternatives)
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable)),'alternatives':list(recall_alternatives)}
        plan = recall_build_plan(self.candidates,capacity,scenario['unavailable'],windows)
        key = recall_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=recall_BASE_CAPACITY, unavailable=(), alternatives=()):
        key,plan,scenario = self.preview(capacity,unavailable,alternatives)
        report = {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                  'support':self.window_support.public(),
                  'queue':[recall_item.public() for recall_item in plan.queue], 'evidence':self.evidence()}
        return report

    def explain(self, reference, alternatives=()):
        source = self.by_reference[reference]
        ticket = next(recall_item for recall_item in self.candidates if recall_item.reference==reference)
        recall_offer = self.options(alternatives).get(reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':recall_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':recall_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':recall_measurement_uncertainty(self.model,recall_perturbation_paths(source,self.geometry)),
                'importance':recall_attribution_breakdown(self.model,self.live_signals[reference]),
                'window':recall_offer.public() if recall_offer else None,
                'cutoff_transition':recall_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(recall_item) for recall_item in self.source.rejected]

    def difference(self, capacity, unavailable, alternatives=()):
        before = self.preview(alternatives=alternatives)[1]
        after = self.preview(capacity,unavailable,alternatives)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':recall_affected(before,after),
                'rewindowed':recall_window_pivot(before,after)}
