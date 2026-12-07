# -*- coding: utf-8 -*-
"""
Xô El Niño — Visão do Usuário (Cidadão Mobile)
Executar: streamlit run usuario.py --server.port 8503
"""
from datetime import datetime
import streamlit as st

from simulacao import (
    CLOSURE_CARE,
    RIVERS,
    SEED_VISIBLE,
    URG,
    VUL_PTS,
    CSS,
    agent4,
    agent5,
    load_state,
    m,
    make_wav,
    maps_route_url,
    md,
    q_score,
    render_topbar,
    river_tab_label,
    save_state,
    steps_html,
    sync_session_widgets,
)

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def toggle_routes(rid):
    state = load_state()
    state["rivers"][rid]["show_routes"] = not state["rivers"][rid]["show_routes"]
    save_state(state)


def toggle_rescue(rid):
    state = load_state()
    state["rivers"][rid]["show_rescue"] = not state["rivers"][rid]["show_rescue"]
    save_state(state)


def render_citizen(river, state):
    rid = river["id"]
    rs = state["rivers"][rid]
    scn = rs["scn"]
    a5 = agent5(river, scn, rs["authorized"], state)
    n = a5["citizen"]
    a4 = agent4(river, state)
    now = datetime.now()
    wk = f"{DIAS[now.weekday()]}, {now.day} de {MESES[now.month - 1]}"

    if n and n["kind"] == "emergencia":
        md(f"<style>.st-key-phone_{rid}{{animation:pulse 1.6s infinite;}}</style>")

    with st.container(key=f"phone_{rid}"):
        md(
            "<div class='sb'><span>5G <i class='bars'><b></b><b></b><b></b><b></b></i></span><span class='island'></span>"
            "<span>82% <i class='batt'><b></b></i></span></div>"
        )
        md(f"<div class='lock'><div class='ldate'>{wk}</div><div class='ltime'>14:35</div></div>")

        if n is None:
            md("<div class='lock-spacer'></div>")
        else:
            crit = " crit" if n["kind"] == "emergencia" else ""
            md(
                f"<div class='notif{crit}' style='--c:{n['color']}'><div class='n-head'><span>{n['header']}</span><span>agora</span></div>"
                f"<div class='n-title'>{n['title']}</div><div class='n-why'>{n['why']}</div>"
                f"<div class='n-dest'>Abrigo de referência: {n['dest']}</div>"
                "<div class='n-hint'>Toque nas opções abaixo para consultar rotas seguras ou solicitar resgate.</div></div>"
            )

            b1, b2 = st.columns(2, gap="small")
            with b1:
                st.button(
                    "Fechar rotas" if rs["show_routes"] else "Rotas seguras",
                    key=f"btn_routes_{rid}",
                    on_click=toggle_routes,
                    args=(rid,),
                )
            with b2:
                st.button(
                    "Fechar ajuda" if rs["show_rescue"] else "Pedir ajuda",
                    key=f"btn_rescue_{rid}",
                    on_click=toggle_rescue,
                    args=(rid,),
                )

            if rs["rescue_ok"]:
                req_id, rank = rs["rescue_ok"]
                md(
                    f"<div class='dcard' style='border-color:#10B981'><b>Pedido {req_id} enviado.</b> Você está na posição <b>{rank}</b> "
                    f"da fila de prioridade da Defesa Civil ({river['name']}). Fique em local seguro e mantenha o celular por perto.</div>"
                )

            if rs["show_routes"]:
                md(f"<div class='dcard'><div class='dh'>O que fazer agora</div>{steps_html(n['steps'])}</div>")
                st.audio(make_wav(n["tone"]), format="audio/wav")
                mn, al = a4["main"], a4["alt"]
                md(
                    f"<div class='dcard'><div class='dh'>Locais seguros disponíveis ({river['name']})</div>"
                    f"<div class='sh-item'><b>Principal:</b> {mn['nome']}<br><span style='opacity:.85'>{mn['end']} • {m(mn['margin'], 1)} m acima da cota prevista</span></div>"
                    f"<div class='sh-item'><b>Alternativo:</b> {al['nome']}<br><span style='opacity:.85'>{al['end']} • {m(al['margin'], 1)} m acima da cota prevista</span></div></div>"
                )
                md(
                    f"<div class='dcard'><div class='dh'>Rota segura recomendada</div><div style='margin-bottom:6px'>Trajeto: {' → '.join(a4['route'])}</div>"
                    f"<div style='margin-bottom:6px'>Tempo estimado: {a4['t_walk']} min a pé • {a4['t_car']} min de carro</div>"
                    f"<div><b>Trechos alagáveis evitados:</b> {a4['avoid']}</div>"
                    f"<a class='map-btn' href='{maps_route_url(a4)}' target='_blank' rel='noopener noreferrer'>Abrir mapa da rota no Google Maps</a></div>"
                )
                if n["kind"] == "encerrado":
                    care = "".join(
                        f"<div class='step'><div class='snum'>{idx}</div><div class='stx' style='font-size:14.5px'>{tx}</div></div>"
                        for idx, tx in enumerate(CLOSURE_CARE, 1)
                    )
                    md(f"<div class='dcard'><div class='dh'>Cuidados de saúde pós-inundação</div>{care}</div>")

            if rs["show_rescue"]:
                with st.form(f"rescue_form_{rid}", clear_on_submit=True):
                    st.markdown(f"**Solicitar ajuda da Defesa Civil ({river['name']})**")
                    locais = [f"{a['rua']} — {a['bairro']}" for a in river["areas"]] + ["Outro local (informo na ligação)"]
                    local = st.selectbox("Onde você está?", locais, key=f"rf_local_{rid}")
                    urg = st.radio("Qual é a situação?", list(URG.keys()), key=f"rf_urg_{rid}")
                    qtd = st.number_input("Quantas pessoas precisam de ajuda?", 1, 20, 1, key=f"rf_n_{rid}")
                    vul = st.multiselect("Alguém precisa de cuidado especial?", list(VUL_PTS.keys()), key=f"rf_vul_{rid}")
                    st.caption("Seu pedido entra na fila priorizada da Defesa Civil.")
                    sub = st.form_submit_button("Enviar pedido de socorro", type="primary")
                if sub:
                    latest = load_state()
                    lrs = latest["rivers"][rid]
                    req_id = f"R-{latest['rescue_seq']:04d}"
                    latest["rescue_seq"] += 1
                    lrs["queue"].append(
                        dict(
                            id=req_id,
                            hora=datetime.now().strftime("%H:%M"),
                            local=local,
                            pessoas=int(qtd),
                            urg=URG[urg],
                            vuln=list(vul),
                            obs=urg,
                            origem="Notificação do cidadão",
                        )
                    )
                    visible = [r for r in lrs["queue"] if not r.get("seed") or lrs["scn"] in SEED_VISIBLE]
                    ordered = sorted(visible, key=lambda r: -q_score(r))
                    lrs["rescue_ok"] = [req_id, [r["id"] for r in ordered].index(req_id) + 1]
                    lrs["show_rescue"] = False
                    save_state(latest)
                    st.rerun()

        md("<div class='lbottom'><span class='homebar'></span></div>")


def main():
    st.set_page_config(
        page_title="Xô El Niño • Usuário",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    state = load_state()
    sync_session_widgets(state)
    md(CSS)
    render_topbar("Visão do Cidadão • Alertas oficiais exibidos após autorização da Defesa Civil", state)

    river_tabs = st.tabs([river_tab_label(r, state) for r in RIVERS])
    for river, rtab in zip(RIVERS, river_tabs):
        with rtab:
            render_citizen(river, state)


if __name__ == "__main__":
    main()