"""Plain-Python input / output types of the calculation engine (no Django imports)."""
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

D = Decimal


class CalculationError(Exception):
    """Blocking error (W-NOFIT, W-ORDER-SEQ, W-NORATE, W-BALANCE...)."""

    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


@dataclass(frozen=True)
class SheetIn:
    code: str
    t: Decimal
    W: Decimal
    L: Decimal
    supply: str = "coil"                          # coil | bundle (FS §7.2)
    coil_trim_mm: Decimal = D("0")                # width margin m_w to be cut from the coil
    coil_scrap_pct: Optional[Decimal] = None      # sigma_coil, head / tail / defects


@dataclass(frozen=True)
class EndIn:
    reference: str
    diameter: Decimal
    sheet: SheetIn
    blank_diameter: Optional[Decimal] = None
    pieces_cal: Optional[int] = None
    jc_g: Decimal = D("0")
    source: str = "bought"                        # bought | stamped (FS §11.4)
    coatings: Tuple[str, ...] = ()                # selected coating rate codes (stamped ends only)

    @property
    def blank(self):
        return self.blank_diameter or self.diameter


@dataclass(frozen=True)
class FormatIn:
    code: str
    d: Decimal
    h: Decimal
    sheet: SheetIn
    w: Decimal
    web: Decimal
    n_cal: Optional[int]
    cans_per_pallet: int
    pads_per_pallet: int
    bottom_end: EndIn
    top_lid: EndIn
    consumable_mode: str = "manual"
    consumable_rates: Dict[str, Decimal] = field(default_factory=dict)   # BOM code -> rate per can
    consumable_sources: Dict[str, str] = field(default_factory=dict)     # BOM code -> measured|estimated
    routing: Tuple[str, ...] = ("coil_cut", "coat", "print", "flan_cut", "weld", "powder", "seam")
    profiles: Dict[str, "ProfileIn"] = field(default_factory=dict)   # machine code -> default profile of the routing


@dataclass(frozen=True)
class PrintIn:
    ink_rate_g_m2: Optional[Decimal] = None
    ink_count: int = 0
    has_overprint: bool = True
    seam_exclusion_mm: Decimal = D("0")
    exclusion: Dict[str, bool] = field(default_factory=lambda: {
        "internal": False, "external": False, "ink": True, "overprint": True})
    waste_pct: Dict[str, Decimal] = field(default_factory=lambda: {
        "internal": D("0"), "external": D("0"), "ink": D("0"), "overprint": D("0")})


@dataclass(frozen=True)
class ProfileIn:
    """Machine rate profile (FS §7.8): the rate is the slowest of the limits it defines."""
    id: Optional[int]
    machine: str
    label: str
    max_sheets_per_hour: Optional[Decimal] = None
    strokes_per_min: Optional[Decimal] = None
    strokes_mode: str = "derived"                 # derived (= flan columns) | fixed
    strokes_per_sheet: Optional[int] = None
    line_speed_m_min: Optional[Decimal] = None
    source: str = "catalogue"


@dataclass(frozen=True)
class MachineIn:
    code: str
    limits: Dict[str, Any]
    default_profile: Optional[ProfileIn] = None


@dataclass(frozen=True)
class OrderOptions:
    """Selections of a production order that override the library defaults (FS §13.1). None / {} = default."""
    supply_form: Optional[str] = None
    coil_trim_mm: Optional[Decimal] = None
    bottom_end_source: Optional[str] = None
    top_lid_source: Optional[str] = None
    profiles: Dict[str, ProfileIn] = field(default_factory=dict)


@dataclass(frozen=True)
class RateSet:
    density: Decimal = D("7850")
    coating_g_m2: Dict[str, Decimal] = field(default_factory=dict)  # every active coating rate code -> g/m²
    strap_m_per_pallet: Decimal = D("11.2")
    film_g_per_pallet: Decimal = D("355")
    unit_prices: Dict[str, Decimal] = field(default_factory=dict)   # BOM code -> price per BOM unit
    currency: Optional[str] = None
    approval_threshold_pct: Optional[Decimal] = None
    machines: Dict[str, MachineIn] = field(default_factory=dict)
    confirmations: Dict[str, str] = field(default_factory=dict)     # machine code -> supplier confirmation text
    versions: Dict[str, Any] = field(default_factory=dict)          # rate code -> {id, effective_from}


# ---- outputs ---------------------------------------------------------------------------
@dataclass
class Warn:
    code: str
    level: str  # info | warning | error
    message: str
    data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BomLineOut:
    line_no: int
    code: str
    designation: str
    level: int
    theoretical: Decimal
    loss: Decimal
    total: Decimal
    unit: str
    unit_price: Optional[Decimal] = None
    amount: Optional[Decimal] = None
    formula_id: str = ""
    trail: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LossOut:
    part: str
    sheet_area_mm2: Decimal
    net_mm2: Decimal
    seam_mm2: Decimal
    skeleton_mm2: Decimal
    margin_mm2: Decimal
    trim_mm2: Decimal
    net_kg: Decimal
    seam_kg: Decimal
    skeleton_kg: Decimal
    margin_kg: Decimal
    trim_kg: Decimal
    pieces_per_sheet: int
    n_geo: int
    n_cal: Optional[int]
    calibration_flag: str  # ok | error | opportunity
    coil_kg: Decimal = D("0")   # coil edge trim, head and tail (coil supply only), on top of the sheet masses


@dataclass
class LineCheckOut:
    machine: str
    check_code: str
    value: Dict[str, Any]
    limit_min: Dict[str, Any]
    limit_max: Dict[str, Any]
    result: str  # ok | warning | info
    supplier_confirmation: Optional[str] = None
    hours: Optional[Decimal] = None
    profile: Optional[ProfileIn] = None           # profile the hours were computed with


@dataclass
class PlanResult:
    bom_lines: List[BomLineOut]
    loss_breakdown: List[LossOut]
    nesting_geometry: Dict[str, Any]
    warnings: List[Warn]
    line_checks: List[LineCheckOut]
    cost: Optional[Dict[str, Any]]
    summary: Dict[str, Any]

    @property
    def has_errors(self):
        return any(w.level == "error" for w in self.warnings)
