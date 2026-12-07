import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional


class RiskLevel(str, Enum):
    OBSERVACAO = "OBSERVACAO"
    ATENCAO = "ATENCAO"
    ALERTA = "ALERTA"
    EMERGENCIA = "EMERGENCIA"
    ENCERRAMENTO = "ENCERRAMENTO"


RISK_SEVERITY = {
    RiskLevel.OBSERVACAO: 1,
    RiskLevel.ATENCAO: 2,
    RiskLevel.ALERTA: 3,
    RiskLevel.EMERGENCIA: 4,
    RiskLevel.ENCERRAMENTO: 0,
}

COOLDOWN_MINUTES = {
    RiskLevel.OBSERVACAO: 360,
    RiskLevel.ATENCAO: 120,
    RiskLevel.ALERTA: 45,
    RiskLevel.EMERGENCIA: 15,
    RiskLevel.ENCERRAMENTO: 0,
}


@dataclass
class SafeLocation:
    name: str
    address: str
    accessibility: List[str] = field(default_factory=list)


@dataclass
class UserPreference:
    user_id: str
    area: str
    audience_profile: str  # Ex: "GERAL", "MOBILIDADE_REDUZIDA", "INSTITUICAO"
    channels: List[str]  # Ex: ["whatsapp", "sms", "push"]
    accessibility_needs: List[str]  # Ex: ["texto", "audio", "icones"]


@dataclass
class ConsolidatedInput:
    event_id: str
    risk_level: RiskLevel
    affected_areas: List[str]
    safe_locations: List[SafeLocation]
    recommended_routes: List[str]
    alert_justification: str
    target_users: List[UserPreference]
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AlertRecord:
    alert_id: str
    event_id: str
    user_id: str
    risk_level: RiskLevel
    status: str  # "PENDING_HUMAN_REVIEW", "SENT", "SUPPRESSED_FATIGUE"
    payloads: Dict[str, object]
    channels: List[str]
    reviewer_id: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    audit_hash: str = ""

    def seal_audit(self) -> None:
        raw = json.dumps(
            {
                "alert_id": self.alert_id,
                "event_id": self.event_id,
                "user_id": self.user_id,
                "risk_level": self.risk_level.value,
                "status": self.status,
                "payloads": self.payloads,
                "reviewer_id": self.reviewer_id,
                "created_at": self.created_at,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        self.audit_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CommunicationAlertAgent:
    def __init__(self) -> None:
        self.user_history: Dict[str, dict] = {}
        self.audit_log: List[AlertRecord] = []
        self.pending_human_queue: Dict[str, AlertRecord] = {}

    def _should_send(self, user_id: str, event_id: str, risk: RiskLevel, now: datetime) -> bool:
        if risk == RiskLevel.ENCERRAMENTO:
            return True

        last = self.user_history.get(user_id)
        if not last:
            return True

        # Escalada de risco rompe o cooldown imediatamente
        if RISK_SEVERITY[risk] > RISK_SEVERITY[last["risk_level"]]:
            return True

        elapsed = now - last["sent_at"]
        cooldown = timedelta(minutes=COOLDOWN_MINUTES[risk])
        return elapsed >= cooldown

    def _select_safe_location(self, locations: List[SafeLocation], profile: str) -> Optional[SafeLocation]:
        if not locations:
            return None
        if profile == "MOBILIDADE_REDUZIDA":
            for loc in locations:
                if "rampa" in loc.accessibility:
                    return loc
        return locations[0]

    def _build_message_content(self, data: ConsolidatedInput, user: UserPreference) -> Dict[str, object]:
        if data.risk_level == RiskLevel.ENCERRAMENTO:
            text = (
                f"ENCERRAMENTO DE ALERTA - {user.area}. {data.alert_justification} "
                "O risco imediato passou. Siga 3 cuidados essenciais de saúde: "
                "1. Não beba água da torneira sem ferver ou tratar com hipoclorito; descarte alimentos molhados pela enchente. "
                "2. Evite contato com lama ou água parada sem botas e luvas para prevenir leptospirose. "
                "3. Só religue a energia com o local seco e verifique rachaduras antes de entrar."
            )
            icons = ["ICON_ALL_CLEAR", "ICON_BOIL_WATER", "ICON_HYGIENE_BOOTS", "ICON_CHECK_ELECTRICITY"]
        else:
            shelter = self._select_safe_location(data.safe_locations, user.audience_profile)
            shelter_txt = f"{shelter.name} ({shelter.address})" if shelter else "ponto alto mais próximo"
            route_txt = data.recommended_routes[0] if data.recommended_routes else "evite áreas alagadas e pontes"

            step_3 = (
                "Se precisar de transporte adaptado, responda AJUDA imediatamente."
                if user.audience_profile == "MOBILIDADE_REDUZIDA"
                else f"Siga pela rota recomendada: {route_txt}."
            )

            text = (
                f"[{data.risk_level.value}] {user.area}: {data.alert_justification} "
                f"O que fazer agora: "
                f"1. Mantenha a calma e desligue a energia elétrica se estiver em área segura. "
                f"2. Dirija-se para {shelter_txt}. "
                f"3. {step_3}"
            )
            icons = ["ICON_FLOOD_ALERT", "ICON_POWER_OFF", "ICON_SAFE_SHELTER", "ICON_SAFE_ROUTE"]

        payloads: Dict[str, object] = {}
        if "texto" in user.accessibility_needs:
            payloads["text"] = text
        if "audio" in user.accessibility_needs:
            clean_audio = text.replace("1.", "Passo 1:").replace("2.", "Passo 2:").replace("3.", "Passo 3:")
            payloads["audio_ssml"] = f'<speak><prosody rate="90%">{clean_audio}</prosody></speak>'
        if "icones" in user.accessibility_needs:
            payloads["icons"] = icons

        return payloads

    def process_event(self, data: ConsolidatedInput) -> List[AlertRecord]:
        generated: List[AlertRecord] = []

        for idx, user in enumerate(data.target_users, start=1):
            if user.area not in data.affected_areas:
                continue

            alert_id = f"ALT-{data.event_id}-{idx:04d}"

            if not self._should_send(user.user_id, data.event_id, data.risk_level, data.timestamp):
                record = AlertRecord(
                    alert_id=alert_id,
                    event_id=data.event_id,
                    user_id=user.user_id,
                    risk_level=data.risk_level,
                    status="SUPPRESSED_FATIGUE",
                    payloads={},
                    channels=user.channels,
                )
                record.seal_audit()
                self.audit_log.append(record)
                continue

            payloads = self._build_message_content(data, user)

            # Portão obrigatório de Revisão Humana para EMERGENCIA
            if data.risk_level == RiskLevel.EMERGENCIA:
                record = AlertRecord(
                    alert_id=alert_id,
                    event_id=data.event_id,
                    user_id=user.user_id,
                    risk_level=data.risk_level,
                    status="PENDING_HUMAN_REVIEW",
                    payloads=payloads,
                    channels=user.channels,
                )
                record.seal_audit()
                self.pending_human_queue[alert_id] = record
                self.audit_log.append(record)
                generated.append(record)
            else:
                record = self._dispatch(alert_id, data, user, payloads, reviewer_id=None)
                generated.append(record)

        return generated

    def approve_emergency_alert(self, alert_id: str, reviewer_id: str, edited_text: Optional[str] = None) -> AlertRecord:
        record = self.pending_human_queue.pop(alert_id)
        if edited_text and "text" in record.payloads:
            record.payloads["text"] = edited_text
            if "audio_ssml" in record.payloads:
                record.payloads["audio_ssml"] = f'<speak><prosody rate="90%">{edited_text}</prosody></speak>'

        record.status = "SENT"
        record.reviewer_id = reviewer_id
        record.seal_audit()
        self.user_history[record.user_id] = {
            "risk_level": record.risk_level,
            "sent_at": datetime.now(timezone.utc),
        }
        self.audit_log.append(record)
        return record

    def _dispatch(
        self,
        alert_id: str,
        data: ConsolidatedInput,
        user: UserPreference,
        payloads: Dict[str, object],
        reviewer_id: Optional[str],
    ) -> AlertRecord:
        record = AlertRecord(
            alert_id=alert_id,
            event_id=data.event_id,
            user_id=user.user_id,
            risk_level=data.risk_level,
            status="SENT",
            payloads=payloads,
            channels=user.channels,
            reviewer_id=reviewer_id,
        )
        record.seal_audit()
        self.user_history[user.user_id] = {
            "risk_level": data.risk_level,
            "sent_at": data.timestamp,
        }
        self.audit_log.append(record)
        return record

    def generate_civil_defense_report(self, event_id: str) -> Dict[str, object]:
        event_logs = [r for r in self.audit_log if r.event_id == event_id]
        return {
            "report_generated_at": datetime.now(timezone.utc).isoformat(),
            "event_id": event_id,
            "total_processed": len(event_logs),
            "sent_count": sum(1 for r in event_logs if r.status == "SENT"),
            "pending_human_review": sum(1 for r in event_logs if r.status == "PENDING_HUMAN_REVIEW"),
            "suppressed_by_anti_fatigue": sum(1 for r in event_logs if r.status == "SUPPRESSED_FATIGUE"),
            "audit_hashes": [r.audit_hash for r in event_logs],
        }