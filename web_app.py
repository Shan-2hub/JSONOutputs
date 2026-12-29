import json
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from json_outputs.fuzz import run_fuzz
from json_outputs.models import Ticket
from json_outputs.service import ExtractionError, InputBudgetError, extract_ticket

load_dotenv()

st.set_page_config(page_title="JSON Outputs Lab", page_icon="🧩", layout="wide")
st.title("JSON Outputs Lab")
st.caption("Topic 9 · Create and validate machine-consumable JSON outputs")
st.markdown(
    "Explore schema-first validation, strict structured output, bounded repair, "
    "type-coercion rejection, and deterministic fuzz testing."
)

with st.sidebar:
    st.header("Runtime")
    key_available = bool(os.getenv("OPENAI_API_KEY"))
    st.write("OpenAI API key:", "Configured" if key_available else "Not configured")
    st.caption("Local schema, coercion and fuzz exercises work without an API key. "
               "Live extraction requires an OpenAI API key configured in Render Environment.")
    st.divider()
    st.code("python -m pytest -q", language="bash")
    st.caption("The hosted service runs the same package and testable core as the CLI.")

tabs = st.tabs(["Overview", "Schema & validation", "Live extraction", "Fuzz benchmark", "Evidence"])

with tabs[0]:
    st.subheader("Assessment coverage")
    cols = st.columns(5)
    tasks = [
        ("Task 1", "Schema first", "Pydantic model is the source of truth; JSON Schema is derived."),
        ("Task 2", "Structured output", "OpenAI response_format uses strict JSON Schema."),
        ("Task 3", "Repair loop", "Validation errors are fed back with a maximum of three attempts."),
        ("Task 4", "Type coercion", 'Strict validation rejects "5" when an integer is required.'),
        ("Task 5", "Fuzz test", "100 deterministic noisy JSON inputs measured before and after repair."),
    ]
    for col, (number, name, desc) in zip(cols, tasks):
        with col:
            st.metric(number, name)
            st.caption(desc)
    st.info("Safety invariant: unvalidated model output is never returned as a Ticket.")

with tabs[1]:
    st.subheader("Pydantic model → JSON Schema")
    st.json(Ticket.model_json_schema())
    st.subheader("Validate a sample payload")
    default_payload = {"title": "Checkout fails", "severity": 4, "tags": ["payments", "urgent"]}
    raw = st.text_area("JSON payload", value=json.dumps(default_payload, indent=2), height=180)
    if st.button("Validate JSON", key="validate"):
        try:
            ticket = Ticket.model_validate_json(raw, strict=True)
            st.success("Valid Ticket — strict validation passed.")
            st.json(ticket.model_dump())
        except Exception as exc:
            st.error(f"Rejected: {exc}")

with tabs[2]:
    st.subheader("Extract a support ticket with strict model output")
    prompt = st.text_area(
        "Issue description",
        value="The checkout page returns an error for every customer. Mark it urgent.",
        height=120,
    )
    if not key_available:
        st.warning("Set OPENAI_API_KEY in Render → Environment to enable live model extraction.")
    if st.button("Extract validated ticket", disabled=not key_available):
        try:
            with st.spinner("Requesting structured output and validating it…"):
                ticket = extract_ticket(prompt, trace_path="traces/runtime.jsonl")
            st.success("Validated ticket returned.")
            st.json(ticket.model_dump())
        except (ExtractionError, InputBudgetError, RuntimeError, ValueError) as exc:
            st.error(str(exc))
            st.caption("The unvalidated response is not exposed.")
        except Exception as exc:
            st.error(f"Unexpected execution error: {type(exc).__name__}: {exc}")

with tabs[3]:
    st.subheader("100-case deterministic fuzz benchmark")
    if st.button("Run fuzz benchmark"):
        results = run_fuzz(trace_path="traces/fuzz_results.jsonl")
        st.session_state["fuzz_results"] = results
    results = st.session_state.get("fuzz_results")
    if results:
        c1, c2, c3 = st.columns(3)
        c1.metric("Noisy inputs", results["inputs"])
        c2.metric("Before repair", f'{results["success_rate_before_percent"]}%')
        c3.metric("After repair", f'{results["success_rate_after_percent"]}%')
        st.json(results)
        st.caption("Syntax-only normalization is applied; strict type errors remain rejected.")

with tabs[4]:
    st.subheader("Project evidence")
    readme = Path("README.md")
    if readme.exists():
        st.markdown(readme.read_text(encoding="utf-8"))
    traces = Path("traces")
    if traces.exists():
        st.subheader("Available trace files")
        for path in sorted(traces.glob("*.jsonl")):
            st.write(f"**{path.name}** · {path.stat().st_size} bytes")
            if st.checkbox(f"Preview {path.name}", key=f"trace_{path.name}"):
                st.code(path.read_text(encoding="utf-8")[-6000:], language="json")
