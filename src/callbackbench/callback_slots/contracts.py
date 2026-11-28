from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class recall_WindowSupport:
    low: float
    high: float
    samples: int

    def public(self):
        return {'low': self.low, 'high': self.high, 'samples': self.samples}


@dataclass(frozen=True, slots=True)
class recall_Candidate:
    reference: str
    area: str
    prediction: float
    band: tuple[float,float]
    request: int
    priority: float
    reasons: tuple[str,...]
    cutoff: float
    signals: tuple[dict,...]
    deadline: int
    source_revision: int

    def public(self):
        return {'reference': self.reference, 'area': self.area, 'prediction': self.prediction,
                'band': self.band, 'request': self.request, 'priority': self.priority, 'reasons': self.reasons,
                'cutoff': self.cutoff, 'signals': self.signals, 'deadline': self.deadline,
                'source_revision': self.source_revision}

@dataclass(frozen=True, slots=True)
class recall_WindowOption:
    gap: float
    prediction: float
    band: tuple[float,float]
    reduction: float
    supported: bool
    reasons: tuple[str,...]

    def public(self):
        return {'gap': self.gap, 'prediction': self.prediction, 'band': self.band,
                'reduction': self.reduction, 'supported': self.supported, 'reasons': self.reasons}


@dataclass(frozen=True, slots=True)
class recall_WindowOffer:
    reference: str
    original_gap: float
    original_prediction: float
    request: int
    options: tuple[recall_WindowOption,...]
    selected: recall_WindowOption | None

    @property
    def reduction(self):
        return self.selected.reduction if self.selected else 0.

    @property
    def state(self):
        return 'eligible' if self.selected else 'none'

    def public(self):
        return {'reference': self.reference, 'original_gap': self.original_gap,
                'original_prediction': self.original_prediction, 'request': self.request,
                'state': self.state, 'reduction': self.reduction,
                'selected': self.selected.public() if self.selected else None,
                'options': [recall_option.public() for recall_option in self.options]}


@dataclass(frozen=True, slots=True)
class recall_Placement:
    candidate: recall_Candidate
    state: str
    units: int
    position: int | None
    resolution: tuple[str,...]
    window: recall_WindowOffer | None = None

    @property
    def rewindowed(self):
        return bool(self.state == 'scheduled' and self.window and self.window.selected)

    @property
    def arranged_gap(self):
        """Span actually arranged; null unless the ticket is scheduled under a chosen alternative."""
        return self.window.selected.gap if self.rewindowed else None

    @property
    def arranged_prediction(self):
        """Calibrated no-show the batch should expect from the span actually arranged."""
        return self.window.selected.prediction if self.rewindowed else self.candidate.prediction

    def public(self):
        return {**self.candidate.public(), 'state': self.state, 'units': self.units,
                'position': self.position, 'resolution': self.resolution,
                'arranged_gap': self.arranged_gap, 'arranged_prediction': self.arranged_prediction,
                'window': self.window.public() if self.window else None}

@dataclass(frozen=True, slots=True)
class recall_Plan:
    budget: int
    remaining: int
    queue: tuple[recall_Placement,...]
    area_usage: tuple[tuple[str,int],...]

    def summary(self):
        recall_totals = {}
        for recall_item in self.queue:
            recall_totals[recall_item.state] = recall_totals.get(recall_item.state, 0) + 1
        recall_windows = [recall_item for recall_item in self.queue if recall_item.window]
        return {'capacity': self.budget, 'used': self.budget-self.remaining, 'remaining': self.remaining,
                'states': recall_totals, 'by_area': dict(self.area_usage), 'total': len(self.queue),
                'rewindowed': sum(recall_item.rewindowed for recall_item in recall_windows),
                'reduction': round(sum(recall_item.window.selected.reduction for recall_item in recall_windows if recall_item.rewindowed), 6)}
