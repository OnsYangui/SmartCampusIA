"""SA-67 — Configuration de l'agent du chat, lue et réglée depuis le Dashboard responsable."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class AgentTool(BaseModel):
    code: str
    name: str
    description: str
    source: str | None  # la source dont l'outil dépend
    roles: list[str]  # visiteur, candidat
    writes: bool  # modifie des données : confirmation explicite du candidat (SA-63)
    enabled: bool  # autorisé par le responsable
    usable: bool  # autorisé et sa source aussi : l'agent peut l'appeler


class AgentSource(BaseModel):
    code: str
    description: str
    enabled: bool
    tools: list[str]  # les outils qui en dépendent


class AgentConfigurationOut(BaseModel):
    tools: list[AgentTool]
    sources: list[AgentSource]
    updated_at: datetime | None  # dernier changement ; None tant que tout est par défaut


class AgentConfigurationPatch(BaseModel):
    """Seuls les outils et sources cités changent : {"tools": {"frais_formation": false}}."""

    model_config = ConfigDict(extra="forbid")

    tools: dict[str, bool] = {}
    sources: dict[str, bool] = {}

    @model_validator(mode="after")
    def _au_moins_un(self) -> "AgentConfigurationPatch":
        if not self.tools and not self.sources:
            raise ValueError("Indiquez au moins un outil ou une source à modifier")
        return self


# SA-63 — Confirmation explicite d'une opération proposée par l'agent dans le chat.
class ConfirmationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: bool  # true : « Confirmer », false : « Annuler »


class ConfirmationOut(BaseModel):
    id: str
    status: str  # la décision du candidat : confirmee, annulee (pas le résultat métier)
    message: str  # la réponse de l'assistant, ajoutée à la conversation
    result: dict | None = None
    outcome: str | None = None  # le résultat métier (result.statut) : ok, brouillon, creneau_pris…
