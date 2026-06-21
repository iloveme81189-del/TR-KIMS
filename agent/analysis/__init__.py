"""
TR-KIMS AI Agent — __init__ for analysis package
"""
from agent.analysis.tat_calculator import calculate, TATMetrics, metrics_to_dict
from agent.analysis.anomaly_detector import detect as detect_anomalies
from agent.analysis.ai_insights import generate_insights

__all__ = ["calculate", "TATMetrics", "metrics_to_dict", "detect_anomalies", "generate_insights"]
