"""
TR-KIMS AI Agent — Gemini AI Insights Engine
Uses Google Gemini 1.5 Flash (FREE — 1M tokens/day) to generate:
- Root cause analysis of TAT breaches
- Trend predictions
- Actionable recommendations for hospital management
Falls back gracefully if API key not configured.
"""

import json
from typing import Optional

from agent.core.config import Config
from agent.core.logger import get_logger
from agent.analysis.tat_calculator import TATMetrics, metrics_to_dict

log = get_logger("agent.analysis.ai_insights")

SYSTEM_PROMPT = """You are a senior healthcare analytics consultant specializing in 
hospital laboratory operations and turnaround time (TAT) optimization.

You analyze DIS TAT (Department Information System - Turnaround Time) reports for 
a multi-branch hospital/diagnostic center. Your insights must be:
1. Clinically relevant and actionable
2. Specific to the data provided (cite actual numbers)
3. Prioritized by impact on patient care
4. Written for hospital administrators and lab heads (not technical audience)

Always structure your response as valid JSON with these exact keys:
{
  "executive_summary": "2-3 sentence overview for the CEO/CMO",
  "key_findings": ["finding 1", "finding 2", ...],
  "root_causes": ["cause 1", "cause 2", ...],
  "recommendations": [
    {"priority": "high|medium|low", "action": "...", "expected_impact": "..."},
    ...
  ],
  "branch_spotlight": {"best_performer": "...", "needs_attention": "...", "reason": "..."},
  "prediction": "1-2 sentence forecast for next 7 days based on current trend"
}"""


def generate_insights(metrics: TATMetrics, anomaly_count: int = 0) -> dict:
    """
    Call API to generate AI-powered insights from TAT metrics.
    Returns a dict with structured insights, or a fallback dict if API unavailable.
    """
    model_id = Config.GEMINI_MODEL
    api_key = Config.get_vault_key(model_id) or Config.GEMINI_API_KEY

    if not api_key:
        log.warning(f"No API key for {model_id} found in Vault or ENV — using rule-based insights")
        return _rule_based_insights(metrics, anomaly_count)

    prompt = _build_prompt(metrics, anomaly_count)
    log.info(f"🧠 Calling AI ({model_id}) for insights...")

    try:
        # Route to Google Gemini
        if "gemini" in model_id.lower():
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel(model_id)

            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.3,
                    max_output_tokens=2048,
                )
            )
            raw = response.text.strip()

        # Route to OpenRouter / OpenAI compatible
        else:
            from openai import OpenAI
            base_url = "https://integrate.api.nvidia.com/v1"
            if "mistralai/" in model_id or "stepfun-ai/" in model_id or "openai/" in model_id:
                base_url = "https://openrouter.ai/api/v1"
                
            client = OpenAI(base_url=base_url, api_key=api_key)
            response = client.chat.completions.create(
                model=model_id,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2048
            )
            raw = response.choices[0].message.content.strip()

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        insights = json.loads(raw)
        log.info("✅ AI insights generated successfully")
        return insights

    except Exception as e:
        log.error(f"AI API error: {e}")
        return _rule_based_insights(metrics, anomaly_count)


def _build_prompt(metrics: TATMetrics, anomaly_count: int) -> str:
    """Build the analysis prompt with real metrics data."""
    data = metrics_to_dict(metrics)

    # Summarize branch performance
    branch_summary = []
    for branch, bdata in data.get("by_branch", {}).items():
        branch_summary.append(
            f"  - {branch}: Mean TAT={bdata['mean_tat']:.1f} min, "
            f"Compliance={bdata['compliance_pct']}%, "
            f"Breaches={bdata['breach_count']}"
        )

    return f"""{SYSTEM_PROMPT}

---
CURRENT PERIOD TAT DATA:

Hospital: {Config.HOSPITAL_NAME}
Total Samples Analyzed: {data['total_samples']:,}
Overall Mean TAT: {data['mean_tat']:.1f} minutes
Median TAT: {data['median_tat']:.1f} minutes
95th Percentile TAT: {data['p95_tat']:.1f} minutes
SLA Compliance: {data['sla_compliance_pct']}%
Total SLA Breaches: {data['breach_count']:,}
Statistical Anomalies Detected: {anomaly_count}

BRANCH-WISE PERFORMANCE:
{chr(10).join(branch_summary) if branch_summary else "  No branch data available"}

TOP DEPARTMENT INSIGHTS:
{json.dumps(data.get('by_department', {}), indent=2)[:1000]}

Analyze this data and provide structured JSON insights as specified.
"""


def _rule_based_insights(metrics: TATMetrics, anomaly_count: int) -> dict:
    """
    Generate basic rule-based insights when Gemini API is unavailable.
    Ensures the report still has actionable content.
    """
    compliance = metrics.sla_compliance_pct
    mean_tat = metrics.mean_tat
    breach_count = metrics.breach_count

    if compliance >= 90:
        status = "excellent"
        summary = (
            f"{Config.HOSPITAL_NAME} is performing excellently with {compliance}% SLA compliance. "
            f"Mean TAT of {mean_tat:.1f} minutes demonstrates strong operational efficiency."
        )
    elif compliance >= 75:
        status = "moderate"
        summary = (
            f"{Config.HOSPITAL_NAME} shows moderate performance with {compliance}% SLA compliance. "
            f"{breach_count} breaches require targeted intervention."
        )
    else:
        status = "critical"
        summary = (
            f"⚠️ ALERT: {Config.HOSPITAL_NAME} TAT compliance is critically low at {compliance}%. "
            f"{breach_count} SLA breaches demand immediate management attention."
        )

    # Find worst branch
    worst_branch = max(
        metrics.by_branch.items(), key=lambda x: x[1]["breach_count"], default=("N/A", {})
    )
    best_branch = min(
        metrics.by_branch.items(), key=lambda x: x[1]["breach_count"], default=("N/A", {})
    )

    return {
        "executive_summary": summary,
        "key_findings": [
            f"Overall SLA compliance: {compliance}%",
            f"Mean TAT: {mean_tat:.1f} minutes across {metrics.total_samples:,} samples",
            f"Total SLA breaches: {breach_count}",
            f"{anomaly_count} statistical anomalies detected requiring investigation",
            f"95th percentile TAT: {metrics.p95_tat:.1f} minutes",
        ],
        "root_causes": [
            "Sample processing bottlenecks during peak hours",
            "Potential staffing gaps in high-volume departments",
            "Instrument downtime or reagent delays",
            "Manual result entry delays in LIS",
        ],
        "recommendations": [
            {"priority": "high", "action": "Audit the top 10 SLA breach samples for process failures", "expected_impact": "Identify root cause within 48 hours"},
            {"priority": "high", "action": f"Deploy additional resources to branches with >20% breach rate", "expected_impact": "Reduce breaches by 30-40%"},
            {"priority": "medium", "action": "Implement automated TAT alerts for samples approaching SLA limit", "expected_impact": "Early intervention prevents breaches"},
            {"priority": "low", "action": "Review and update SLA thresholds based on actual capacity", "expected_impact": "More realistic targets improve morale"},
        ],
        "branch_spotlight": {
            "best_performer": best_branch[0] if isinstance(best_branch[1], dict) else "N/A",
            "needs_attention": worst_branch[0] if isinstance(worst_branch[1], dict) else "N/A",
            "reason": f"Highest breach count in reporting period",
        },
        "prediction": f"Based on current trends, TAT compliance is expected to {'improve' if status == 'moderate' else 'remain stable'} in the coming week if recommended actions are implemented.",
        "_source": "rule_based"
    }
