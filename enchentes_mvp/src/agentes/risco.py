# -*- coding: utf-8 -*-
"""
Agente 3 — Avaliação de Risco Territorial e Impacto Populacional
[TODO - Colega Responsável]: Implementar cálculo de áreas afetadas, ETA e abrigos.
"""
from typing import Any, Dict


class RiskAssessmentAgent:
    def evaluate(
        self,
        river: Dict[str, Any],
        dados_monitoramento: Dict[str, Any],
        dados_previsao: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Recebe as saídas do Monitoramento e da Previsão.
        Retorna áreas afetadas, população exposta e rotas/abrigos recomendados.
        """
        areas = [dict(a, eta=None) for a in river.get("areas", [])]
        shelters = river.get("shelters", {})
        main_sh = dict(shelters.get("A", {"nome": "Abrigo Principal", "end": "-", "alt": 10.0}), margin=5.0)
        alt_sh = dict(shelters.get("B", {"nome": "Abrigo Alternativo", "end": "-", "alt": 9.0}), margin=4.0)

        return {
            "areas": areas,
            "pop_total": 0,
            "critical": [],
            "vuln_total": 0,
            "main": main_sh,
            "alt": alt_sh,
            "route": river.get("route", []),
            "avoid": river.get("avoid", ""),
            "t_walk": river.get("t_walk", 10),
            "t_car": river.get("t_car", 5),
        }