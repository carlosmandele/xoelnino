# -*- coding: utf-8 -*-
"""
Agente 1 — Monitoramento e Validação de Telemetria (Regras do Firmware Wokwi ESP32)
"""
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class RegistroValido:
    tempo_min: int
    nivel_cm: float


@dataclass
class ConfigMonitoramento:
    ponto_id: str = "PONTO_RIO_01"
    nivel_min_valido_cm: float = 0.0
    nivel_max_valido_cm: float = 450.0
    max_variacao_coerente_cm_min: float = 60.0

    limiar_atencao_cm: float = 250.0
    limiar_alerta_cm: float = 320.0
    limiar_emergencia_cm: float = 380.0

    limiar_taxa_atencao: float = 1.5
    limiar_taxa_alerta: float = 5.0
    limiar_taxa_emergencia: float = 12.0

    max_historico: int = 12
    janela_suavizacao: int = 3
    passo_minutos: int = 5


class MonitoringAgent:
    def __init__(
        self,
        config: Optional[ConfigMonitoramento] = None,
        persisted_state: Optional[dict] = None,
    ) -> None:
        self.cfg = config or ConfigMonitoramento()
        self.store = persisted_state if persisted_state is not None else {}
        self.historico: List[RegistroValido] = [
            RegistroValido(tempo_min=item["tempo_min"], nivel_cm=item["nivel_cm"])
            for item in self.store.get("historico", [])
        ]
        self.ultimo_estado_valido: str = self.store.get("ultimo_estado_valido", "Normal")
        self.passo_simulacao: int = int(self.store.get("passo_simulacao", 0))

    def _sync_store(self) -> None:
        self.store["historico"] = [
            {"tempo_min": r.tempo_min, "nivel_cm": r.nivel_cm} for r in self.historico
        ]
        self.store["ultimo_estado_valido"] = self.ultimo_estado_valido
        self.store["passo_simulacao"] = self.passo_simulacao

    def classificar_estado(self, nivel_cm: float, taxa_cm_min: float) -> str:
        gravidade_nivel = 0
        if nivel_cm >= self.cfg.limiar_emergencia_cm:
            gravidade_nivel = 3
        elif nivel_cm >= self.cfg.limiar_alerta_cm:
            gravidade_nivel = 2
        elif nivel_cm >= self.cfg.limiar_atencao_cm:
            gravidade_nivel = 1

        gravidade_taxa = 0
        if taxa_cm_min >= self.cfg.limiar_taxa_emergencia:
            gravidade_taxa = 3
        elif taxa_cm_min >= self.cfg.limiar_taxa_alerta:
            gravidade_taxa = 2
        elif taxa_cm_min >= self.cfg.limiar_taxa_atencao:
            gravidade_taxa = 1

        gravidade_final = max(gravidade_nivel, gravidade_taxa)
        return {3: "Emergencia", 2: "Alerta", 1: "Atencao", 0: "Normal"}[gravidade_final]

    def _adicionar_ao_historico(self, tempo_min: int, nivel_cm: float) -> None:
        if len(self.historico) < self.cfg.max_historico:
            self.historico.append(RegistroValido(tempo_min=tempo_min, nivel_cm=nivel_cm))
        else:
            self.historico = self.historico[1:] + [
                RegistroValido(tempo_min=tempo_min, nivel_cm=nivel_cm)
            ]

    def processar_leitura(
        self,
        nivel_cm: float,
        modo_simulacao: str = "OK",
        taxa_forcada_cm_min: Optional[float] = None,
    ) -> Dict[str, object]:
        tempo_min = self.passo_simulacao * self.cfg.passo_minutos
        self.passo_simulacao += 1
        modo = (modo_simulacao or "OK").strip().upper()

        if modo == "TIMEOUT":
            self._sync_store()
            return self._montar_saida(
                tempo_min, False, None, None, self.ultimo_estado_valido, "Falha_Sem_Comunicacao"
            )

        if modo == "FALHA":
            self._sync_store()
            return self._montar_saida(
                tempo_min, False, None, None, self.ultimo_estado_valido, "Falha_Leitura_Ausente"
            )

        if nivel_cm < self.cfg.nivel_min_valido_cm or nivel_cm > self.cfg.nivel_max_valido_cm:
            self._sync_store()
            return self._montar_saida(
                tempo_min, False, round(nivel_cm, 2), 0.0, self.ultimo_estado_valido, "Falha_Fora_De_Faixa"
            )

        if taxa_forcada_cm_min is None and self.historico:
            ultima = self.historico[-1]
            delta_min = float(tempo_min - ultima.tempo_min)
            if delta_min > 0:
                taxa_inst = abs(nivel_cm - ultima.nivel_cm) / delta_min
                if taxa_inst > self.cfg.max_variacao_coerente_cm_min:
                    self._sync_store()
                    return self._montar_saida(
                        tempo_min, False, round(nivel_cm, 2), 0.0, self.ultimo_estado_valido, "Falha_Salto_Incoerente"
                    )

        self._adicionar_ao_historico(tempo_min, nivel_cm)

        if taxa_forcada_cm_min is not None:
            taxa_cm_min = float(taxa_forcada_cm_min)
        elif len(self.historico) >= 2:
            idx_base = max(0, len(self.historico) - self.cfg.janela_suavizacao)
            delta_janela = float(tempo_min - self.historico[idx_base].tempo_min)
            taxa_cm_min = (
                (nivel_cm - self.historico[idx_base].nivel_cm) / delta_janela
                if delta_janela > 0
                else 0.0
            )
        else:
            taxa_cm_min = 0.0

        estado_atual = self.classificar_estado(nivel_cm, taxa_cm_min)
        self.ultimo_estado_valido = estado_atual
        self._sync_store()

        return self._montar_saida(
            tempo_min, True, round(nivel_cm, 2), round(taxa_cm_min, 2), estado_atual, "OK"
        )

    def _montar_saida(
        self,
        tempo_min: int,
        leitura_valida: bool,
        nivel_cm: Optional[float],
        taxa_cm_min: Optional[float],
        estado_ponto: str,
        status_sensor: str,
    ) -> Dict[str, object]:
        return {
            "ponto_id": self.cfg.ponto_id,
            "tempo_simulado_min": tempo_min,
            "estado_ponto": estado_ponto,
            "nivel_atual_cm": nivel_cm,
            "taxa_subida_cm_min": taxa_cm_min,
            "diagnostico_sensor": status_sensor,
            "leitura_valida": leitura_valida,
            "historico_recente": [
                {"tempo_min": r.tempo_min, "nivel_cm": r.nivel_cm} for r in self.historico
            ],
        }