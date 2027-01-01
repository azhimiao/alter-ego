"""Public request and graph contracts. Unknown command fields are rejected."""
from __future__ import annotations
from datetime import date as CalendarDay
from typing import Annotated, Literal
from pydantic import BaseModel, Field, ConfigDict, StringConstraints, field_validator, model_validator
from .common import today

Profile = Literal["demo", "personal"]
Sex = Literal["female", "male"]
Layer = Literal["surface", "muscle", "neural", "visceral"]
Grade = Literal["measured", "inferred", "general_mechanism", "self_report", "record"]
Metric = Literal["sleep", "hr", "hrv", "pain", "stress", "mood", "steps", "breathing"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,max_length=80)]
Region = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{0,100}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True,min_length=1,max_length=800)]
Weight = Annotated[float, Field(ge=0,le=1)]
Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d\d-\d\d$")]

class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)

    @field_validator("date", check_fields=False)
    @classmethod
    def actual_date(cls, value: str) -> str:
        if not value:
            return value
        iso = CalendarDay.fromisoformat(value).isoformat()
        if not ("1900-01-01" <= iso <= today()):
            raise ValueError("请选择今天或以前的日期")
        return iso

class Unlock(DTO):
    ticket: str = Field(min_length=20, max_length=180)

class Update(DTO):
    revision: int = Field(ge=0)

class BodySection(DTO):
    """Relative dimensions of a clothed silhouette, never imaging data."""
    level: float = Field(gt=0,lt=1)
    width: float = Field(gt=0,lt=1)
    depth: float | None = Field(gt=0,lt=1,default=None)

class Shape(DTO):
    sex: Sex
    build: float = Field(ge=-1, le=1, default=0)
    posture: float = Field(ge=-1, le=1, default=0)
    height: int | None = Field(default=None,ge=120,le=230)
    sections: list[BodySection] = Field(default_factory=list, max_length=7)

    @field_validator("sections")
    @classmethod
    def check_sections(cls, sections: list[BodySection]):
        if sections:
            if [p.level for p in sections] != [.94,.82,.73,.62,.53,.42,.2]:
                raise ValueError("照片拟合截面不完整，请重新提取。")
            if any(p.depth is None for p in sections) and any(p.depth is not None for p in sections):
                raise ValueError("侧面比例不完整，请重新提取。")
        return sections

class Appearance(Update):
    shape: Shape

class Sense(Update):
    text: ShortText
    noteDate: Day | None = None

    @field_validator("noteDate")
    @classmethod
    def valid_day(cls, value: str | None):
        return cls.actual_date(value) if value else value

class CompanionExchange(DTO):
    user: ShortText
    reply: str = Field(min_length=1, max_length=1600)


class CompanionTurn(DTO):
    text: ShortText
    history: list[CompanionExchange] = Field(default_factory=list, max_length=8)
    mode: Literal["listen", "explore", "steps"] = "listen"
    useContext: bool = Field(default=False, strict=True)
    sex: Sex = "female"


class CompanionNote(Sense):
    consent: bool = Field(strict=True)


class Override(Update):
    id: str = Field(min_length=1,max_length=90)
    reason: ShortText

class Seal(Update):
    title: Label
    persona: bool = False
    regionId: Region = ""

class Recall(DTO):
    question: ShortText

class PairQuery(DTO):
    x: Metric
    y: Metric
    lag: int = Field(ge=0, le=30)

class Plan(Update):
    title: Label
    x: Metric
    y: Metric
    lag: Literal[0,1,2]
    days: Literal[14,30,60,90]
    direction: Literal["positive","negative"]

    @model_validator(mode="after")
    def check_pair(self):
        if self.x == self.y and self.lag == 0:
            raise ValueError("同一天请选择两个不同的指标")
        return self

class SaveFork(Update):
    id: Literal["base","mind","body"]
    days: Literal[14,90]

class Commit(Update):
    token: str = Field(max_length=120)
    replace: bool = False
    selected: list[int] = Field(default_factory=list, max_length=1024)
    date: Day

class MetricConfirmation(Update):
    token: str = Field(max_length=120)
    replace: bool = False
    date: Day
    selectedMetrics: list[Metric] | None = Field(default=None, max_length=8)
    globalPain: bool = False

class Visit(Update):
    rootId: str | None = Field(default=None,max_length=96)
    date: Day
    institution: Label
    department: Label
    diagnosis: str = Field(min_length=1,max_length=400)
    evidenceAtTime: list[Annotated[str, StringConstraints(max_length=300)]] = Field(max_length=10)
    prescriptionOrPlan: str = Field(default="",max_length=600)
    regionId: Region = ""
    symptomScore: float | None = Field(default=None, ge=0,le=10)
    note: str = Field(default="",max_length=600)

class ShareOptions(DTO):
    redacted: bool = True
    includeSeries: bool = True
    roots: list[str] | None = Field(default=None,max_length=500)
    regionId: Region = ""

class Share(ShareOptions):
    revision: int = Field(ge=0)
    minutes: Literal[5,15,30,60,1440]

class Reset(Update):
    confirmation: str

class SpatialAnchor(DTO):
    regionId: Region
    label: str
    position: tuple[float,float,float]
    recommendedLayer: Layer

class DirectorCommand(DTO):
    cameraPreset: Literal["full","shoulder","brain","heart","visceral","ghost_compare","region"]
    activeXRayLayer: Layer
    highlightRegionIds: list[str]
    toggleGhostCheckpointId: str | None = None

class Node(DTO):
    id: str
    label: str
    domain: Literal["biological","neural","psychological","cognitive","behavioral","social","environmental"]
    role: Literal["initial_trigger","maintaining_factor","leverage_node","symptom_manifestation"]
    evidenceGrade: Grade
    confidence: Weight
    spatialAnchor: SpatialAnchor | None = None
    metricDisplay: str | None = None
    userOverrideStatus: Literal["accepted","disputed","revised"] | None = None

class Edge(DTO):
    id: str
    fromNodeId: str
    toNodeId: str
    channel: Literal["psycho_to_soma","soma_to_psycho","intra_domain"]
    mechanismSummary: str
    evidenceGrade: Grade
    confidence: Weight
    lagHours: int | None = None

class Mismatch(DTO):
    id: str
    subjectiveNarrative: str
    objectiveSignal: str
    hypothesis: str
    confidence: Weight
    disputedByUser: bool

class Intervention(DTO):
    id: str
    channel: Literal["psychological","physiological","combined"]
    title: str
    targetNodeId: str
    actionDescription: str
    predictedSomaticDelta: str
    predictedPsychoDelta: str
    evidenceGrade: Grade
    remaining: dict[str, float]

class OrchestratorResponse(DTO):
    id: str
    assistantReply: str
    directorCommand: DirectorCommand
    updatedNodes: list[Node]
    updatedEdges: list[Edge]
    mismatches: list[Mismatch]
    interventions: list[Intervention]
    observations: dict
    alternatives: list[dict]
    signals: list[dict]
    evidenceIds: list[str]
    challengeHistory: list[dict]
    question: str
    comparable: bool
    model: dict
    contextNotes: list[dict]
    auditCount: int
    logic: str
    trace: list[str]
    createdAt: str
