#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Fri Aug 22 03:59:11 2025

@author: aaishakeshari
"""

import re
import datetime as dt
from typing import Dict, List, Tuple
import streamlit as st

# ---------------------------
# FAKE DATA (three demo clients)
# ---------------------------
TODAY = dt.date.today()

clients = {
    "Client A (Rescue)": {
        "id": "A001",
        "name": "Anita Singh",
        "hsbc_aum": 18_500_000,
        "aum_90d_delta_pct": -11.0,
        "last_meeting_days": 65,
        "notes": [
            "Missed the last two check-ins. Client raised concerns about fee transparency and asked for a clear DPM fee breakdown.",
        ],
        "emails": [
            "Hi, we still haven't received the DPM fee breakdown you promised last week. Also waiting on refund status from ticket 88321."
        ],
        "calls": [
            "Client expressed irritation with the refund delay. Wants a portfolio review once fees are clarified."
        ],
        "research_opens": [],
    },
    "Client B (Wallet)": {
        "id": "B001",
        "name": "Daniel Moore",
        "hsbc_aum": 28_000_000,
        "aum_90d_delta_pct": +1.5,
        "last_meeting_days": 21,
        "notes": [
            "Sale of the business completed on 12 July. Exploring private credit. Mentioned inbound funds from Keystone Bank."
        ],
        "emails": [],
        "calls": [],
        "research_opens": ["CIO: Short-Duration IG", "Private Credit 101"],
    },
    "Client C (Acquisition/COI)": {
        "id": "C001",
        "name": "Mei Chen",
        "hsbc_aum": 12_000_000,
        "aum_90d_delta_pct": +0.8,
        "last_meeting_days": 30,
        "notes": [
            "Met with COI A. Wong (law firm partner). Wong also advises Prospects D and E. Client asked for intro for spouse to open an account."
        ],
        "emails": [],
        "calls": [],
        "research_opens": [],
    },
}

# ---------------------------
# SIMPLE NLP EXTRACTOR (rules + confidences)
# ---------------------------

TOPIC_LEX = {
    "Liquidity": [r"\b(liquidity|cash|proceeds|sale|exit|ipo|dividend)\b"],
    "Fees": [r"\b(fee|fees|charges|transparen)\w*"],
    "Servicing": [r"\b(refund|delay|ticket|complaint|service)\b"],
    "Alternatives": [r"\b(private credit|hedge fund|alternatives|private equity|pe)\b"],
    "ESG": [r"\b(ESG|sustainable|impact)\b"],
    "Tax": [r"\b(tax)\b"],
    "Legacy/Estate": [r"\b(estate|legacy|inheritance|trust)\b"],
    "Real Estate": [r"\b(property|real estate)\b"],
    "FX": [r"\b(FX|foreign exchange|currency)\b"],
}

CUSTODIANS = ["Keystone Bank", "Oakridge Custody", "Northport", "First Harbor"]

def ext_entities(text: str) -> Dict:
    entities = {}
    # Spouse / family
    if re.search(r"\bspouse\b", text, re.I):
        entities["FamilyLink"] = {"type": "Spouse", "confidence": 0.9}
    # COI
    m = re.search(r"\bCOI\s+([A-Z]\.\s*\w+)", text)
    if m:
        entities["COI"] = {"name": m.group(1), "confidence": 0.85}
    # Custodian names
    for c in CUSTODIANS:
        if re.search(re.escape(c), text, re.I):
            entities["Custodian"] = {"name": c, "confidence": 0.85}
    return entities

def ext_topics_intents(text: str) -> Tuple[Dict, Dict]:
    topics, intents = {}, {}
    for topic, pats in TOPIC_LEX.items():
        for p in pats:
            if re.search(p, text, re.I):
                topics[topic] = {"present": True, "confidence": 0.8}
                break
    # Intents by pattern
    if re.search(r"\b(please send|you promised|client asked|can you share)\b", text, re.I):
        intents["Ask"] = {"confidence": 0.8}
    if re.search(r"\b(concerned|not comfortable|objection|push back)\b", text, re.I):
        intents["Objection"] = {"confidence": 0.75}
    if re.search(r"\b(considering|exploring|interested)\b", text, re.I):
        intents["Interest"] = {"confidence": 0.8}
    if re.search(r"\b(we decided|client agreed|approved)\b", text, re.I):
        intents["Decision"] = {"confidence": 0.75}
    return topics, intents

def ext_sentiment(text: str) -> Dict:
    # super-simple polarity by topic
    s = {"Servicing": 0.0, "Performance": 0.0}
    if re.search(r"\b(refund|delay|ticket|still waiting|frustrat)\w*\b", text, re.I):
        s["Servicing"] -= 0.4
    if re.search(r"\b(happy|pleased|resolved)\b", text, re.I):
        s["Servicing"] += 0.2
    # Performance proxy (not in examples, included for completeness)
    if re.search(r"\b(performance|return)\b", text, re.I) and re.search(r"\b(worried|concerned|unhappy)\b", text, re.I):
        s["Performance"] -= 0.3
    return s

def ext_commitments(text: str) -> List[Dict]:
    commits = []
    patt = r"(we will|please send|you promised|client asked)\s+(.*?)(?:\.|$)"
    for m in re.finditer(patt, text, re.I):
        phrase = m.group(0)
        item = re.sub(r"(we will|please send|you promised|client asked)\s+", "", phrase, flags=re.I)
        # naive due date extraction
        due = None
        if re.search(r"\blast week\b", text, re.I):
            due = TODAY - dt.timedelta(days=7)
        commits.append({
            "text": item.strip(),
            "owner": "Assigned RM",
            "due_date": due.isoformat() if due else (TODAY + dt.timedelta(days=7)).isoformat(),
            "status": "Open",
            "confidence": 0.8
        })
    return commits

def ext_life_events(text: str) -> List[Dict]:
    le = []
    m = re.search(r"sale of the business completed on (\d{1,2}\s+\w+)", text, re.I)
    if m:
        # assume this year
        date_str = f"{m.group(1)} {TODAY.year}"
        le.append({"type": "BusinessSale", "effective_date": date_str, "confidence": 0.85})
    if re.search(r"\bIPO\b", text):
        le.append({"type": "IPO", "effective_date": None, "confidence": 0.7})
    return le

def extractor(text: str) -> Dict:
    ents = ext_entities(text)
    topics, intents = ext_topics_intents(text)
    sent = ext_sentiment(text)
    commits = ext_commitments(text)
    life = ext_life_events(text)
    # compute a crude confidence summary (min of components that exist)
    confs = [v.get("confidence", 0.8) for v in ents.values()] + \
            [v.get("confidence", 0.8) for v in topics.values()] + \
            [0.8 if intents else 0.7] + \
            [0.8 if any(abs(v) > 0.01 for v in sent.values()) else 0.6] + \
            [c["confidence"] for c in commits] + \
            [l["confidence"] for l in life]
    overall = min(confs) if confs else 0.6
    return {
        "entities": ents,
        "topics": topics,
        "intents": intents,
        "sentiment": sent,
        "commitments": commits,
        "life_events": life,
        "confidence": overall
    }

# ---------------------------
# SCORING (deterministic math for demo)
# ---------------------------

def churn_score(aum_90d_delta_pct: float, service_sent_trend: float, missed_meetings: bool, overdue_commitments: bool) -> Tuple[int, List[str]]:
    # Normalize inputs to 0..1 where higher is worse
    aum_component = max(0.0, min(1.0, -aum_90d_delta_pct / 15.0))  # -15% -> 1.0 risk
    service_component = max(0.0, min(1.0, -service_sent_trend / 0.5))  # -0.5 -> 1.0 risk
    meet_component = 1.0 if missed_meetings else 0.0
    commit_component = 1.0 if overdue_commitments else 0.0
    score = 100 * (0.35*service_component + 0.25*commit_component + 0.20*aum_component + 0.20*meet_component)
    reasons = []
    if aum_component > 0.01: reasons.append(f"AUM {aum_90d_delta_pct:+.0f}% over 90d")
    if service_component > 0.01: reasons.append("Service sentiment falling")
    if meet_component > 0.01: reasons.append("Missed recent meetings")
    if commit_component > 0.01: reasons.append("Overdue commitment")
    return int(round(score)), reasons

def wallet_potential(hsbc_aum: int, life_events: List[Dict], text: str) -> Tuple[Tuple[int,int], int, List[str]]:
    uplift_low, uplift_high = 0, 0
    reasons = []
    if any(le["type"] == "BusinessSale" for le in life_events) or re.search(r"\bsale|exit|proceeds\b", text, re.I):
        uplift_low += 17_000_000; uplift_high += 27_000_000; reasons.append("Recent business sale")
    if re.search(r"\bKeystone Bank\b", text):
        uplift_low += 3_000_000; uplift_high += 5_000_000; reasons.append("External custodian mentioned")
    ptw_low = hsbc_aum + uplift_low
    ptw_high = hsbc_aum + uplift_high if uplift_high>0 else hsbc_aum + int(0.2*hsbc_aum)
    ptw_mid = (ptw_low + ptw_high)//2
    leakage_pct = int(round(100 * max(0, ptw_mid - hsbc_aum) / ptw_mid)) if ptw_mid>0 else 0
    return (ptw_low, ptw_high), leakage_pct, reasons

def acquisition_score(text: str) -> Tuple[int, List[str]]:
    fit = 0
    timing = 0
    reasons = []
    # Fit signals
    if re.search(r"\b(partner|founder|c[- ]?suite|coo|ceo|cio)\b", text, re.I):
        fit += 40; reasons.append("Senior role")
    if re.search(r"\b(london|hk|singapore|zurich)\b", text, re.I):
        fit += 15; reasons.append("Target geography")
    # Timing signals
    if re.search(r"\b(sale|exit|ipo)\b", text, re.I):
        timing += 50; reasons.append("Liquidity event")
    # COI proximity uplift
    if re.search(r"\bCOI\s+[A-Z]\.\s*\w+", text):
        timing += 10; reasons.append("COI path")
    score = max(0, min(100, fit + timing))
    return score, reasons

def narrative_delta(client_key: str) -> str:
    if client_key.startswith("Client A"):
        return "Service sentiment ↓0.4 over 60 days due to refund delays; fee breakdown commitment overdue since 5 Aug."
    if client_key.startswith("Client B"):
        return "Business sale on 12 July; inbound from Keystone Bank; exploring private credit; CIO notes opened last week."
    if client_key.startswith("Client C"):
        return "COI A. Wong offers warm path to Prospects D/E; client requested spouse onboarding."
    return "No recent changes."

def one_paragraph_summary(client_key: str) -> str:
    if client_key.startswith("Client A"):
        return ("Anita has shown increasing service frustration around a refund and fee transparency, "
                "with two missed check-ins and AUM −11% over 90 days. Priority is to acknowledge the delay, "
                "fulfil the fee breakdown promise, and reset with a CIO review.")
    if client_key.startswith("Client B"):
        return ("Daniel completed a business sale in July, has inbound funds from an external custodian, and "
                "engaged with CIO notes on short-duration IG and private credit. Priority is a post-liquidity cash plan "
                "and DPM discussion.")
    if client_key.startswith("Client C"):
        return ("Mei has a strong COI link via A. Wong and requested spouse onboarding. Priority is to secure the warm "
                "introduction and coordinate onboarding with suitability brief.")
    return "No summary available."

# ---------------------------
# UI
# ---------------------------
st.set_page_config(page_title="Client Narrative Demo", page_icon="📈", layout="wide")
st.title("Client Narrative Demo (Streamlit)")

tabs = st.tabs(["🧠 NLP Extractor", "🧩 Client 360", "✅ Action Cards"])

# --- Tab 1: NLP Extractor ---
with tabs[0]:
    st.subheader("Paste a note/email/call report")
    default_text = ("Hi, we still haven't received the DPM fee breakdown you promised last week. "
                    "Also waiting on refund status from ticket 88321. "
                    "Client expressed irritation with the refund delay.")
    text = st.text_area("Raw text", value=default_text, height=180)
    if st.button("Extract"):
        result = extractor(text)
        if result["confidence"] < 0.7:
            st.warning("Low confidence extraction. (Hidden below 0.7 in production.)")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("**Entities**")
            st.json(result["entities"])
            st.markdown("**Life Events**")
            st.json(result["life_events"])
        with col2:
            st.markdown("**Topics**")
            st.json(result["topics"])
            st.markdown("**Intents**")
            st.json(result["intents"])
        with col3:
            st.markdown("**Sentiment (topic-level)**")
            st.json(result["sentiment"])
            st.markdown("**Commitments**")
            st.json(result["commitments"])
        st.info(f"Overall extraction confidence: {result['confidence']:.2f}")

# --- Tab 2: Client 360 ---
with tabs[1]:
    st.subheader("Client 360")
    client_key = st.selectbox("Select client", list(clients.keys()))
    c = clients[client_key]
    # Build a combined text corpus for simple scoring
    corpus = " ".join(c["notes"] + c["emails"] + c["calls"])

    # Sentiment trend (demo): infer from extractor result on corpus
    sent = extractor(corpus)["sentiment"]
    service_trend = sent.get("Servicing", 0.0)

    missed_meetings = c["last_meeting_days"] > 60
    overdue_commitments = any("promised" in t.lower() or "overdue" in t.lower() for t in c["emails"] + c["notes"])

    churn, churn_reasons = churn_score(
        c["aum_90d_delta_pct"], service_trend, missed_meetings, overdue_commitments
    )
    ptw_range, leakage, wallet_reasons = wallet_potential(c["hsbc_aum"], extractor(corpus)["life_events"], corpus)
    acq, acq_reasons = acquisition_score(corpus)

    left, right = st.columns([1.2, 1])
    with left:
        st.markdown("**Narrative Delta**")
        st.write(narrative_delta(client_key))
        st.markdown("**Relationship Summary**")
        st.write(one_paragraph_summary(client_key))

    with right:
        st.markdown("**Scores**")
        st.metric("Churn (0–100)", churn, help=", ".join(churn_reasons) or "—")
        st.metric("Wallet Leakage %", leakage, help=", ".join(wallet_reasons) or "—")
        st.metric("Acquisition (0–100)", acq, help=", ".join(acq_reasons) or "—")
        st.caption("Hover the ⓘ tooltips to see reason codes.")

    st.markdown("---")
    st.markdown("**Portfolio / Service / Events (demo stubs)**")
    colp, cols, cole = st.columns(3)
    with colp:
        st.write(f"HSBC AUM: £{c['hsbc_aum']:,}")
        st.write(f"AUM Δ90d: {c['aum_90d_delta_pct']}%")
    with cols:
        st.write(f"Last meeting: {c['last_meeting_days']} days ago")
        st.write(f"Service sentiment (trend): {service_trend:+.2f}")
    with cole:
        if ptw_range:
            st.write(f"Predicted Total Wallet: £{ptw_range[0]:,}–£{ptw_range[1]:,}")
        st.write(f"Research opens: {', '.join(c['research_opens']) if c['research_opens'] else '—'}")

# --- Tab 3: Action Cards ---
with tabs[2]:
    st.subheader("Ranked Actions & Draft Outreach")

    def action_cards(client_key: str) -> List[Dict]:
        c = clients[client_key]
        corpus = " ".join(c["notes"] + c["emails"] + c["calls"])
        sent = extractor(corpus)["sentiment"]
        service_trend = sent.get("Servicing", 0.0)
        missed_meetings = c["last_meeting_days"] > 60
        overdue_commitments = any("promised" in t.lower() or "overdue" in t.lower() for t in c["emails"] + c["notes"])
        churn, churn_reasons = churn_score(c["aum_90d_delta_pct"], service_trend, missed_meetings, overdue_commitments)
        ptw_range, leakage, wallet_reasons = wallet_potential(c["hsbc_aum"], extractor(corpus)["life_events"], corpus)
        acq, acq_reasons = acquisition_score(corpus)

        cards = []
        if churn >= 70:
            cards.append({
                "title": "Rescue: Service + Fees",
                "priority": "High",
                "why": f"{', '.join(churn_reasons)}",
                "do": "Call within 24h; acknowledge ticket #88321; offer CIO review + fee clarity.",
                "draft": f"Hi {c['name'].split()[0]},\n\n"
                         "I’m sorry for the delay you’ve experienced and for the outstanding fee breakdown. "
                         "I will send the detailed DPM fees and an update on the refund today. "
                         "Could we schedule a brief portfolio review this week to ensure everything is aligned?\n\n"
                         "Best regards,\nYour RM"
            })
        if leakage >= 30:
            cards.append({
                "title": "Wallet Capture: Post-liquidity plan",
                "priority": "High",
                "why": f"{', '.join(wallet_reasons)}",
                "do": "Propose DPM + short-duration IG ladder; include post-liquidity cash plan.",
                "draft": f"Hi {c['name'].split()[0]},\n\n"
                         "Congratulations on your recent business sale. Given the additional liquidity and inbound from your external custodian, "
                         "I suggest we review a Discretionary Portfolio solution alongside a short-duration investment-grade ladder to manage cash efficiently. "
                         "Happy to walk you through options and next steps.\n\n"
                         "Best,\nYour RM"
            })
        if acq >= 70:
            cards.append({
                "title": "COI Intro: Spouse onboarding",
                "priority": "Medium",
                "why": "Strong COI proximity; client requested spouse onboarding.",
                "do": "Ask A. Wong for warm intro; send spouse onboarding pack.",
                "draft": f"Dear {c['name'].split()[0]},\n\n"
                         "Following our conversation with A. Wong, I would be delighted to support onboarding for your spouse. "
                         "I can share a concise overview of our service and prepare the initial documentation in advance. "
                         "Would a brief call this week work to align next steps?\n\n"
                         "Kind regards,\nYour RM"
            })
        # Always sort High > Medium > Low
        prio_rank = {"High": 1, "Medium": 2, "Low": 3}
        cards.sort(key=lambda x: prio_rank.get(x["priority"], 3))
        return cards

    client_key = st.selectbox("Select client for actions", list(clients.keys()), key="act_select")
    cards = action_cards(client_key)

    if not cards:
        st.info("No high-priority actions. Check another client.")
    else:
        for i, card in enumerate(cards, 1):
            with st.container(border=True):
                st.markdown(f"### {card['title']}  ·  **{card['priority']}**")
                st.markdown(f"**Why now:** {card['why']}")
                st.markdown(f"**Do next:** {card['do']}")
                show = st.expander("Open draft")
                with show:
                    draft = st.text_area("Edit before sending", value=card["draft"], height=160, key=f"draft{i}")
                    st.caption("In production this would send via approved channel and auto-archive to the record.")
                    st.button("Send & Log (demo)", key=f"send{i}")
