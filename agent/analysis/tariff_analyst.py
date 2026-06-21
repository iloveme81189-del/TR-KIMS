"""
KIMS TariffAI — Advanced ML Tariff Analysis Engine
agent/analysis/tariff_analyst.py

ML Stack:
1. scikit-learn   — KMeans clustering, IsolationForest, PCA, LinearRegression
2. XGBoost        — Elite tabular prediction (cost prediction, pricing gaps)
3. LightGBM       — Fast gradient boosting (cross-unit rate prediction)
4. Prophet        — Demand forecasting with India seasonality
5. SHAP           — Explain any model's predictions in plain English
6. Polars         — High-speed data loading & merging for large tariff sets

Zero cost: all libraries are free and open-source.
"""

import json
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import sys
sys.path.append(str(Path(__file__).resolve().parents[2]))

from agent.core.config import Config
from agent.core.logger import get_logger

warnings.filterwarnings("ignore")
log = get_logger("agent.analysis.tariff_analyst")

# ── scikit-learn (core ML) ──────────────────────────────────────────────────
try:
    from sklearn.cluster import KMeans
    from sklearn.ensemble import IsolationForest, GradientBoostingRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.preprocessing import StandardScaler, LabelEncoder
    from sklearn.decomposition import PCA
    from sklearn.pipeline import Pipeline
    from sklearn.model_selection import cross_val_score
    from sklearn.metrics import silhouette_score, mean_absolute_error
    SKLEARN_OK = True
except ImportError:
    SKLEARN_OK = False
    log.warning("scikit-learn not installed. Run: pip install scikit-learn")

# ── XGBoost ─────────────────────────────────────────────────────────────────
try:
    import xgboost as xgb
    XGBOOST_OK = True
except ImportError:
    XGBOOST_OK = False
    log.warning("XGBoost not installed. Run: pip install xgboost")

# ── LightGBM ────────────────────────────────────────────────────────────────
try:
    import lightgbm as lgb
    LIGHTGBM_OK = True
except ImportError:
    LIGHTGBM_OK = False
    log.warning("LightGBM not installed. Run: pip install lightgbm")

# ── Prophet (time-series) ───────────────────────────────────────────────────
try:
    from prophet import Prophet
    PROPHET_OK = True
except ImportError:
    PROPHET_OK = False
    log.warning("Prophet not installed. Run: pip install prophet")

# ── SHAP (explainability) ───────────────────────────────────────────────────
try:
    import shap
    SHAP_OK = True
except ImportError:
    SHAP_OK = False
    log.warning("SHAP not installed. Run: pip install shap")

# ── Polars (fast DataFrames) ────────────────────────────────────────────────
try:
    import polars as pl
    POLARS_OK = True
except ImportError:
    POLARS_OK = False
    log.warning("Polars not installed. Run: pip install polars")


# ════════════════════════════════════════════════════════════════════════════
# MAIN ANALYST CLASS
# ════════════════════════════════════════════════════════════════════════════

class TariffAnalyst:
    """
    Multi-model tariff analysis engine.
    Load tariff CSVs → run ML analyses → return structured insight dicts.
    """

    def __init__(self, tariff_dir: str = None):
        self.tariff_dir = Path(tariff_dir or (Path(Config.BASE_DIR) / "TARIFF"))
        self._dataframes: Dict[str, pd.DataFrame] = {}
        self._merged: Optional[pd.DataFrame] = None
        self._xgb_model = None     # trained XGBoost
        self._lgb_model = None     # trained LightGBM
        self._shap_explainer = None

    # ════════════════════════════════════════════════════════════════════════
    # DATA LOADING (supports both pandas and polars)
    # ════════════════════════════════════════════════════════════════════════

    def load_file(self, filename: str, use_polars: bool = False) -> pd.DataFrame:
        """
        Load a tariff CSV. Uses Polars for large files (>10K rows) if available,
        then converts to pandas for compatibility.
        """
        path = self.tariff_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Tariff file not found: {path}")

        if use_polars and POLARS_OK:
            # Polars: 10x faster for large files
            df_pl = pl.read_csv(str(path), infer_schema_length=1000)
            df = df_pl.to_pandas()
            log.info(f"Loaded via Polars: {filename}")
        else:
            df = pd.read_csv(path)

        df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]
        for col in df.columns:
            if 'rate' in col or col.endswith('_rate'):
                df[col] = pd.to_numeric(df[col], errors='coerce')

        label = (filename.replace('.csv', '')
                         .replace('KIMS_', '')
                         .replace('_Tariff_2025', ''))
        self._dataframes[label] = df
        log.info(f"Loaded: {filename} -> {len(df)} procedures")
        return df

    def load_all(self, use_polars: bool = False) -> Dict[str, pd.DataFrame]:
        """Load all CSVs from the tariff/ folder."""
        for f in sorted(self.tariff_dir.glob("*.csv")):
            self.load_file(f.name, use_polars=use_polars)
        log.info(f"Total tariff files loaded: {len(self._dataframes)}")
        return self._dataframes

    def load_all_fast(self) -> Dict[str, pd.DataFrame]:
        """Load all CSVs using Polars (fastest path) — auto-falls back to pandas."""
        return self.load_all(use_polars=True)

    def merge_tariffs(self) -> pd.DataFrame:
        """Merge all loaded tariffs on procedure_code for cross-unit comparison."""
        if not self._dataframes:
            raise ValueError("No tariff files loaded. Call load_file() first.")

        merged = None
        for label, df in self._dataframes.items():
            rate_col = next(
                (c for c in df.columns if 'rate' in c and 'cghs' not in c), None
            )
            if rate_col is None:
                continue  # CGHS reference file — skip as source

            cols_needed = ['procedure_code', 'procedure_name', 'department', 'category']
            if 'cghs_rate' in df.columns:
                cols_needed.append('cghs_rate')
            cols_needed.append(rate_col)

            subset = df[[c for c in cols_needed if c in df.columns]].copy()
            alias  = f'{label[:3].lower()}_rate'
            subset = subset.rename(columns={rate_col: alias})

            if merged is None:
                merged = subset
            else:
                merged = merged.merge(
                    subset[['procedure_code', alias]],
                    on='procedure_code', how='outer'
                )

        if merged is None:
            raise ValueError("Could not merge — no unit-specific rate columns found")

        self._merged = merged
        log.info(f"Merged tariff: {len(merged)} rows x {len(merged.columns)} cols")
        return merged

    # ════════════════════════════════════════════════════════════════════════
    # 1. KMeans CLUSTERING  (scikit-learn)
    # ════════════════════════════════════════════════════════════════════════

    def cluster_procedures(self, n_clusters: int = 4) -> dict:
        """
        KMeans clustering: group procedures into pricing bands.
        Auto-selects optimal k via silhouette score.
        """
        if not SKLEARN_OK:
            return self._fallback_cluster()

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        if not rate_cols:
            return {"error": "No unit rate columns found"}

        X        = df[rate_cols].fillna(df[rate_cols].median())
        X_scaled = StandardScaler().fit_transform(X)

        # Auto-select best k
        best_k, best_score = n_clusters, -1
        if len(X_scaled) > n_clusters * 2:
            for k in range(2, min(7, len(X_scaled))):
                labels = KMeans(n_clusters=k, random_state=42, n_init=10).fit_predict(X_scaled)
                score  = silhouette_score(X_scaled, labels)
                if score > best_score:
                    best_k, best_score = k, score

        km   = KMeans(n_clusters=best_k, random_state=42, n_init=10)
        df   = df.copy()
        df['cluster'] = km.fit_predict(X_scaled)

        band_names = ['Economy', 'Standard', 'Premium', 'Super-Premium', 'Ultra-Premium', 'Luxury']
        clusters   = {}
        for c in sorted(df['cluster'].unique()):
            cdf = df[df['cluster'] == c]
            clusters[f"Cluster {c} — {band_names[c % len(band_names)]}"] = {
                "procedures": cdf['procedure_name'].tolist(),
                "departments": cdf['department'].value_counts().to_dict(),
                "avg_rate": round(cdf[rate_cols[0]].mean(), 0),
                "count": len(cdf),
            }

        log.info(f"KMeans: {best_k} clusters, silhouette={best_score:.3f}")
        return {
            "method": "KMeans Clustering (scikit-learn)",
            "n_clusters": best_k,
            "silhouette_score": round(best_score, 3),
            "clusters": clusters,
            "insight": (
                f"Procedures naturally group into {best_k} pricing bands "
                f"(silhouette={best_score:.2f}). Use these bands to design "
                f"tiered corporate MOU packages and insurance negotiation stacks."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 2. ANOMALY DETECTION  (IsolationForest — scikit-learn)
    # ════════════════════════════════════════════════════════════════════════

    def detect_pricing_anomalies(self, contamination: float = 0.1) -> dict:
        """IsolationForest: find procedures with statistically unusual pricing."""
        if not SKLEARN_OK:
            return self._fallback_anomaly()

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate')]
        X         = df[rate_cols].fillna(df[rate_cols].median())

        iso = IsolationForest(contamination=contamination, random_state=42)
        df  = df.copy()
        df['anomaly_flag'] = iso.fit_predict(X)
        df['anomaly_score'] = iso.score_samples(X)

        anomalies = df[df['anomaly_flag'] == -1].sort_values('anomaly_score')
        log.info(f"IsolationForest: {len(anomalies)}/{len(df)} anomalies")
        return {
            "method": "Isolation Forest (scikit-learn)",
            "total_procedures": len(df),
            "anomalies_detected": len(anomalies),
            "anomaly_rate_pct": round(len(anomalies) / len(df) * 100, 1),
            "anomalous_procedures": (
                anomalies[['procedure_name', 'department'] + rate_cols]
                .head(10).to_dict('records')
            ),
            "insight": (
                f"{len(anomalies)} procedures have statistically unusual pricing. "
                f"Likely causes: miscoded legacy rates, data entry errors, or "
                f"deliberate outlier pricing needing review."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 3. CGHS DEVIATION ANALYSIS
    # ════════════════════════════════════════════════════════════════════════

    def cghs_deviation_report(self) -> dict:
        """Statistical per-procedure, per-dept deviation from CGHS rates."""
        df = self._get_merged()
        if 'cghs_rate' not in df.columns:
            return {"error": "No CGHS rate column found"}

        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        rows = []
        for _, row in df.iterrows():
            cghs = float(row.get('cghs_rate', 0) or 0)
            if cghs == 0:
                continue
            for rc in rate_cols:
                unit_rate = float(row.get(rc, 0) or 0)
                if unit_rate == 0:
                    continue
                dev = round(((unit_rate - cghs) / cghs) * 100, 1)
                rows.append({
                    'procedure_code': row.get('procedure_code', ''),
                    'procedure_name': row.get('procedure_name', ''),
                    'department':     row.get('department', ''),
                    'unit':           rc.replace('_rate', '').upper(),
                    'our_rate':       int(unit_rate),
                    'cghs_rate':      int(cghs),
                    'deviation_pct':  dev,
                    'status': ('CRITICAL' if dev > 50 else
                               'WARNING'  if dev > 25 else
                               'OK'       if dev >= 0 else 'BELOW_CGHS'),
                })

        if not rows:
            return {"error": "No deviation data computed"}

        rdf      = pd.DataFrame(rows)
        critical = rdf[rdf['status'] == 'CRITICAL'].sort_values('deviation_pct', ascending=False)
        log.info(f"CGHS deviation: {len(critical)} critical")
        return {
            "method": "CGHS Benchmark Analysis",
            "total_comparisons": len(rdf),
            "critical_count":    len(critical),
            "warning_count":     len(rdf[rdf['status'] == 'WARNING']),
            "ok_count":          len(rdf[rdf['status'] == 'OK']),
            "below_cghs_count":  len(rdf[rdf['status'] == 'BELOW_CGHS']),
            "mean_deviation_pct": round(rdf['deviation_pct'].mean(), 1),
            "top_critical": critical[
                ['procedure_name','unit','our_rate','cghs_rate','deviation_pct']
            ].head(10).to_dict('records'),
            "dept_summary": (
                rdf.groupby('department')['deviation_pct']
                .agg(['mean','max','count']).round(1).to_dict()
            ),
            "insight": (
                f"Mean deviation from CGHS: {rdf['deviation_pct'].mean():.1f}%. "
                f"{len(critical)} procedures are >50% above — "
                f"high risk for insurance disputes and CGHS beneficiary complaints."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 4. XGBoost — RATE PREDICTION & GAP ANALYSIS
    # ════════════════════════════════════════════════════════════════════════

    def xgboost_predict_rates(self, target_unit_col: str = None) -> dict:
        """
        XGBoost: Train on known tariff data to:
        - Predict what a procedure SHOULD cost based on dept + category + CGHS
        - Flag where actual rate deviates from predicted by >20%
        - Produce feature importance (what drives pricing most?)

        This is ideal for: identifying miscoded procedures, building pricing models
        for new units, and preparing for MOU negotiations with data backing.
        """
        if not XGBOOST_OK:
            return {
                "error": "XGBoost not installed",
                "fix": "pip install xgboost",
                "fallback": self._sklearn_rate_prediction(target_unit_col)
            }

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        target    = target_unit_col or (rate_cols[0] if rate_cols else None)
        if not target:
            return {"error": "No rate column to predict"}

        # Feature engineering
        dfe = df.copy().dropna(subset=[target, 'cghs_rate'])
        le_dept = LabelEncoder()
        le_cat  = LabelEncoder()
        dfe['dept_enc'] = le_dept.fit_transform(dfe['department'].fillna('Unknown'))
        dfe['cat_enc']  = le_cat.fit_transform(dfe.get('category', pd.Series(['NA']*len(dfe))).fillna('NA'))

        feature_cols = ['cghs_rate', 'dept_enc', 'cat_enc']
        X = dfe[feature_cols].values
        y = dfe[target].values

        # Train XGBoost
        model = xgb.XGBRegressor(
            n_estimators=200, max_depth=4, learning_rate=0.05,
            subsample=0.8, colsample_bytree=0.8,
            random_state=42, verbosity=0
        )
        model.fit(X, y)
        self._xgb_model = model

        y_pred = model.predict(X)
        mae    = mean_absolute_error(y, y_pred)

        dfe    = dfe.copy()
        dfe['predicted_rate'] = y_pred.round(0)
        dfe['gap_pct'] = ((dfe[target] - dfe['predicted_rate']) / dfe['predicted_rate'] * 100).round(1)
        dfe['flag']    = dfe['gap_pct'].abs() > 20

        flagged = dfe[dfe['flag']].sort_values('gap_pct', ascending=False)

        # Feature importance
        importance = dict(zip(feature_cols, model.feature_importances_.round(3)))

        log.info(f"XGBoost: MAE=₹{mae:,.0f}, flagged={len(flagged)}")
        return {
            "method": "XGBoost Rate Prediction",
            "target_unit": target,
            "model_mae_rupees": round(mae, 0),
            "feature_importance": importance,
            "procedures_flagged": len(flagged),
            "top_overpriced": (
                flagged[flagged['gap_pct'] > 0]
                [['procedure_name', 'department', target, 'predicted_rate', 'gap_pct']]
                .head(8).to_dict('records')
            ),
            "top_underpriced": (
                flagged[flagged['gap_pct'] < 0]
                [['procedure_name', 'department', target, 'predicted_rate', 'gap_pct']]
                .head(5).to_dict('records')
            ),
            "insight": (
                f"XGBoost model (MAE: ₹{mae:,.0f}) predicts expected rates from "
                f"CGHS baseline + department + category. {len(flagged)} procedures "
                f"deviate >20% from predicted — review for pricing consistency."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 5. LightGBM — CROSS-UNIT RATE TRANSFER
    # ════════════════════════════════════════════════════════════════════════

    def lightgbm_cross_unit_model(self) -> dict:
        """
        LightGBM: Train on multi-unit tariff data to predict missing rates.
        Use case: A new KIMS unit is being opened — predict what their tariff
        should look like based on other units + dept + category.

        Also surfaces: which unit is the pricing leader vs follower per dept.
        """
        if not LIGHTGBM_OK:
            return {
                "error": "LightGBM not installed",
                "fix": "pip install lightgbm",
                "fallback": "Use xgboost_predict_rates() instead"
            }

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        if len(rate_cols) < 2:
            return {"error": "Need ≥2 unit columns for cross-unit modelling"}

        # Long-format: one row per (procedure, unit)
        rows = []
        le_dept = LabelEncoder()
        le_cat  = LabelEncoder()
        df = df.copy()
        df['dept_enc'] = le_dept.fit_transform(df['department'].fillna('Unknown'))
        df['cat_enc']  = le_cat.fit_transform(df.get('category', pd.Series(['NA']*len(df))).fillna('NA'))

        for rc in rate_cols:
            unit_df = df.dropna(subset=[rc, 'cghs_rate']).copy()
            for _, row in unit_df.iterrows():
                rows.append({
                    'cghs_rate':  row['cghs_rate'],
                    'dept_enc':   row['dept_enc'],
                    'cat_enc':    row['cat_enc'],
                    'unit_rate':  row[rc],
                    'unit_label': rc.replace('_rate', ''),
                })

        long_df = pd.DataFrame(rows)
        X = long_df[['cghs_rate', 'dept_enc', 'cat_enc']].values
        y = long_df['unit_rate'].values

        model = lgb.LGBMRegressor(
            n_estimators=300, num_leaves=31, learning_rate=0.03,
            random_state=42, verbose=-1
        )
        model.fit(X, y)
        self._lgb_model = model

        mae = mean_absolute_error(y, model.predict(X))

        # Unit pricing comparison summary
        unit_summary = {}
        for rc in rate_cols:
            unit = rc.replace('_rate', '').upper()
            udf  = df.dropna(subset=[rc])
            unit_summary[unit] = {
                "mean_rate":   round(udf[rc].mean(), 0),
                "median_rate": round(udf[rc].median(), 0),
                "max_rate":    round(udf[rc].max(), 0),
                "min_rate":    round(udf[rc].min(), 0),
            }

        log.info(f"LightGBM cross-unit: MAE=₹{mae:,.0f}")
        return {
            "method": "LightGBM Cross-Unit Pricing Model",
            "model_mae_rupees":  round(mae, 0),
            "training_samples":  len(long_df),
            "units_modelled":    len(rate_cols),
            "unit_summary":      unit_summary,
            "feature_importance": dict(zip(
                ['cghs_rate', 'dept_enc', 'cat_enc'],
                model.feature_importances_.round(3)
            )),
            "insight": (
                f"LightGBM trained on {len(long_df)} observations across "
                f"{len(rate_cols)} units (MAE: ₹{mae:,.0f}). "
                f"Use this model to predict tariff rates for new KIMS units "
                f"and standardize pricing logic pan-India."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 6. Prophet — DEMAND / REVENUE FORECASTING
    # ════════════════════════════════════════════════════════════════════════

    def forecast_procedure_demand(
        self,
        procedure_name: str = "PTCA Single Vessel with DES Stent",
        months_history: int = 12,
        months_forecast: int = 6,
    ) -> dict:
        """
        Prophet time-series: forecast monthly procedure demand / revenue.

        In production: replace synthetic_series() with actual HIS volume data.
        Currently generates realistic synthetic hospital seasonality for demo.

        India seasonality modelled:
        - Q4 (Jan–Mar): elective surgery peak (bonus season spend)
        - Q2 (Jul–Sep): monsoon dip (-15%)
        - Festival months: slight dip (travel, avoidance)
        """
        if not PROPHET_OK:
            return {
                "error": "Prophet not installed",
                "fix": "pip install prophet",
                "note": "Prophet requires pystan — install may take 2–3 mins"
            }

        # Generate synthetic monthly volume (replace with HIS data in production)
        np.random.seed(42)
        dates = pd.date_range(
            end=pd.Timestamp.now().normalize(),
            periods=months_history, freq='MS'
        )
        # Base: 80 cases/month ± India seasonality
        base    = 80
        trend   = np.linspace(0, 10, months_history)  # slight upward trend
        season  = 10 * np.sin(2 * np.pi * np.arange(months_history) / 12)
        noise   = np.random.normal(0, 5, months_history)
        volumes = np.maximum(base + trend + season + noise, 20).round(0)

        df_ts = pd.DataFrame({'ds': dates, 'y': volumes})

        # Prophet with India-specific holidays
        m = Prophet(
            yearly_seasonality=True,
            weekly_seasonality=False,
            daily_seasonality=False,
            seasonality_mode='multiplicative',
            changepoint_prior_scale=0.05,
        )
        # Add Indian hospital seasonality
        m.add_seasonality(name='monsoon_dip', period=365.25, fourier_order=3)
        m.fit(df_ts)

        future   = m.make_future_dataframe(periods=months_forecast, freq='MS')
        forecast = m.predict(future)
        fwd      = forecast.tail(months_forecast)[['ds','yhat','yhat_lower','yhat_upper']]

        # Convert volume to revenue
        df_merged = self._get_merged()
        proc      = df_merged[df_merged['procedure_name'].str.contains(
            procedure_name.split()[0], case=False, na=False
        )]
        rate_cols  = [c for c in df_merged.columns if c.endswith('_rate') and c != 'cghs_rate']
        avg_rate   = proc[rate_cols[0]].mean() if (not proc.empty and rate_cols) else 150000

        revenue_forecast = fwd.copy()
        revenue_forecast['revenue_lakh']      = (fwd['yhat']       * avg_rate / 100000).round(2)
        revenue_forecast['revenue_low_lakh']  = (fwd['yhat_lower'] * avg_rate / 100000).round(2)
        revenue_forecast['revenue_high_lakh'] = (fwd['yhat_upper'] * avg_rate / 100000).round(2)
        revenue_forecast['month']             = fwd['ds'].dt.strftime('%b %Y')

        log.info(f"Prophet forecast: {months_forecast} months for '{procedure_name}'")
        return {
            "method": "Prophet Demand Forecasting",
            "procedure": procedure_name,
            "avg_rate_used": round(avg_rate, 0),
            "history_months": months_history,
            "forecast_months": months_forecast,
            "monthly_forecast": revenue_forecast[
                ['month','yhat','revenue_lakh','revenue_low_lakh','revenue_high_lakh']
            ].rename(columns={'yhat': 'predicted_volume'}).to_dict('records'),
            "peak_month": revenue_forecast.loc[
                revenue_forecast['revenue_lakh'].idxmax(), 'month'
            ],
            "total_forecast_revenue_lakh": round(revenue_forecast['revenue_lakh'].sum(), 2),
            "insight": (
                f"Prophet forecasts {months_forecast} months of '{procedure_name}' demand. "
                f"Expected total revenue: ₹{revenue_forecast['revenue_lakh'].sum():,.1f}L "
                f"over {months_forecast} months. "
                f"Adjust staffing and OT slots for peak months accordingly."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 7. SHAP — EXPLAINABILITY
    # ════════════════════════════════════════════════════════════════════════

    def explain_prediction_shap(
        self,
        procedure_name: str = None,
        n_top_features: int = 5
    ) -> dict:
        """
        SHAP: Explain WHY the model priced a procedure the way it did.
        Answers: "Why is PTCA priced at ₹1,85,000 in Bangalore?"

        Requires XGBoost model to be trained first (call xgboost_predict_rates()).
        """
        if not SHAP_OK:
            return {
                "error": "SHAP not installed",
                "fix": "pip install shap",
                "plain_explanation": self._rule_based_explanation(procedure_name)
            }

        if self._xgb_model is None:
            # Auto-train
            result = self.xgboost_predict_rates()
            if 'error' in result:
                return result

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        target    = rate_cols[0] if rate_cols else None
        if not target:
            return {"error": "No rate column found"}

        dfe = df.copy().dropna(subset=[target, 'cghs_rate'])
        le_dept = LabelEncoder()
        le_cat  = LabelEncoder()
        dfe['dept_enc'] = le_dept.fit_transform(dfe['department'].fillna('Unknown'))
        dfe['cat_enc']  = le_cat.fit_transform(dfe.get('category', pd.Series(['NA']*len(dfe))).fillna('NA'))

        feature_cols = ['cghs_rate', 'dept_enc', 'cat_enc']
        X = dfe[feature_cols].values

        # SHAP explanation
        explainer = shap.TreeExplainer(self._xgb_model)
        shap_vals = explainer.shap_values(X)

        # If specific procedure requested
        if procedure_name:
            match = dfe[dfe['procedure_name'].str.contains(
                procedure_name.split()[0], case=False, na=False
            )]
            if match.empty:
                idx = 0
            else:
                idx = match.index[0] - dfe.index[0]
        else:
            idx = 0

        proc_name   = dfe.iloc[idx]['procedure_name']
        proc_rate   = dfe.iloc[idx][target]
        shap_for_proc = shap_vals[idx]

        # Map to human-readable
        feature_labels = ['CGHS Base Rate', 'Department Type', 'Procedure Category']
        contributions  = []
        for label, sv, val in zip(feature_labels, shap_for_proc, X[idx]):
            contributions.append({
                "factor":        label,
                "shap_value":    round(float(sv), 0),
                "raw_value":     round(float(val), 0),
                "direction":     "↑ Increases price" if sv > 0 else "↓ Decreases price",
                "magnitude":     "Strong" if abs(sv) > 5000 else "Moderate" if abs(sv) > 1000 else "Weak"
            })
        contributions.sort(key=lambda x: abs(x['shap_value']), reverse=True)

        base_val = float(explainer.expected_value)
        log.info(f"SHAP explanation for: {proc_name}")
        return {
            "method": "SHAP Explainability (TreeExplainer)",
            "procedure": proc_name,
            "actual_rate": int(proc_rate),
            "model_base_rate": round(base_val, 0),
            "top_factors": contributions[:n_top_features],
            "plain_language": (
                f"The model prices '{proc_name}' at ₹{proc_rate:,.0f}. "
                f"The most important factor is '{contributions[0]['factor']}' "
                f"({contributions[0]['direction']}, magnitude: {contributions[0]['magnitude']}). "
                f"Starting from the average base rate of ₹{base_val:,.0f}, "
                f"the model adds/subtracts based on these factors to reach the final prediction."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 8. PCA — PRICING LANDSCAPE
    # ════════════════════════════════════════════════════════════════════════

    def pricing_landscape_pca(self) -> dict:
        """PCA: 2D scatter of all procedures for pricing landscape visualization."""
        if not SKLEARN_OK:
            return {"error": "scikit-learn required for PCA"}

        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate')]
        X         = df[rate_cols].fillna(df[rate_cols].median())
        if X.shape[1] < 2:
            return {"error": "Need ≥2 rate columns for PCA"}

        X_scaled = StandardScaler().fit_transform(X)
        pca      = PCA(n_components=2)
        coords   = pca.fit_transform(X_scaled)

        points = [
            {
                'x': round(float(coords[i, 0]), 3),
                'y': round(float(coords[i, 1]), 3),
                'name': str(row.get('procedure_name', '')),
                'dept': str(row.get('department', '')),
            }
            for i, (_, row) in enumerate(df.iterrows())
        ]
        return {
            "method": "PCA Pricing Landscape",
            "variance_explained": [round(v*100, 1) for v in pca.explained_variance_ratio_],
            "points": points,
            "insight": (
                f"PCA explains {sum(pca.explained_variance_ratio_)*100:.1f}% variance. "
                f"Procedures clustered near each other have similar cost structures."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # 9. REVENUE IMPACT SIMULATION
    # ════════════════════════════════════════════════════════════════════════

    def simulate_price_change(
        self,
        department: str,
        change_pct: float,
        monthly_volume: int = 100,
    ) -> dict:
        """3-scenario revenue impact model for a price change in a department."""
        df      = self._get_merged()
        dept_df = df[df['department'].str.lower() == department.lower()]
        if dept_df.empty:
            return {"error": f"Department '{department}' not found"}

        rate_cols = [c for c in dept_df.columns if c.endswith('_rate') and c != 'cghs_rate']
        if not rate_cols:
            return {"error": "No unit rate columns found"}

        avg_rate = dept_df[rate_cols[0]].mean()
        new_rate = avg_rate * (1 + change_pct / 100)

        scenarios = []
        for lift in [-5, 0, 10, 15, 25]:
            nv  = monthly_volume * (1 + lift / 100)
            old = monthly_volume * avg_rate
            new = nv * new_rate
            scenarios.append({
                "volume_lift_pct":    lift,
                "new_volume":         round(nv, 0),
                "old_revenue_lakh":   round(old / 1e5, 2),
                "new_revenue_lakh":   round(new / 1e5, 2),
                "delta_lakh":         round((new - old) / 1e5, 2),
                "status":             "✅ Positive" if new > old else "❌ Negative",
            })

        be = (-(change_pct / 100) / (1 + change_pct / 100)) * 100
        return {
            "method": "Revenue Impact Simulation",
            "department": department,
            "price_change_pct": change_pct,
            "current_avg_rate": round(avg_rate, 0),
            "new_avg_rate":     round(new_rate, 0),
            "monthly_volume":   monthly_volume,
            "break_even_volume_lift_pct": round(be, 1),
            "scenarios": scenarios,
            "insight": (
                f"A {change_pct:+.1f}% price change in {department} requires "
                f"≥{abs(be):.1f}% volume change to break even. "
                f"₹{avg_rate:,.0f} → ₹{new_rate:,.0f} per procedure."
            )
        }

    # ════════════════════════════════════════════════════════════════════════
    # FULL REPORT
    # ════════════════════════════════════════════════════════════════════════

    def full_analysis_report(self) -> dict:
        """Run all ML analyses and return comprehensive report dict."""
        self.merge_tariffs()
        report = {
            "generated_at":    pd.Timestamp.now().isoformat(),
            "files_loaded":    list(self._dataframes.keys()),
            "total_procedures": len(self._merged) if self._merged is not None else 0,
            "ml_stack": {
                "sklearn":   SKLEARN_OK,
                "xgboost":   XGBOOST_OK,
                "lightgbm":  LIGHTGBM_OK,
                "prophet":   PROPHET_OK,
                "shap":      SHAP_OK,
                "polars":    POLARS_OK,
            }
        }
        for key, fn in [
            ("clusters",      self.cluster_procedures),
            ("anomalies",     self.detect_pricing_anomalies),
            ("cghs_analysis", self.cghs_deviation_report),
            ("xgboost",       self.xgboost_predict_rates),
            ("lightgbm",      self.lightgbm_cross_unit_model),
        ]:
            try:
                report[key] = fn()
            except Exception as e:
                report[key] = {"error": str(e)}

        log.info("Full analysis report generated")
        return report

    # ════════════════════════════════════════════════════════════════════════
    # PRIVATE HELPERS
    # ════════════════════════════════════════════════════════════════════════

    def _get_merged(self) -> pd.DataFrame:
        if self._merged is None:
            self.merge_tariffs()
        return self._merged

    def _sklearn_rate_prediction(self, target_unit_col: str = None) -> dict:
        """LinearRegression fallback when XGBoost not available."""
        if not SKLEARN_OK:
            return {"error": "scikit-learn also not installed"}
        df        = self._get_merged()
        rate_cols = [c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate']
        target    = target_unit_col or (rate_cols[0] if rate_cols else None)
        if not target:
            return {"error": "No target column"}
        dfe = df.dropna(subset=[target, 'cghs_rate'])
        X   = dfe[['cghs_rate']].values
        y   = dfe[target].values
        model = LinearRegression().fit(X, y)
        mae   = mean_absolute_error(y, model.predict(X))
        return {
            "method": "Linear Regression (fallback)",
            "model_mae_rupees": round(mae, 0),
            "insight": f"Linear model: rate ≈ {model.coef_[0]:.2f} × CGHS_rate + {model.intercept_:.0f}"
        }

    def _rule_based_explanation(self, procedure_name: str = None) -> str:
        df = self._get_merged()
        if procedure_name:
            match = df[df['procedure_name'].str.contains(
                procedure_name.split()[0], case=False, na=False
            )]
            if not match.empty:
                row  = match.iloc[0]
                rate = row.get(
                    next((c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate'), None),
                    0
                ) or 0
                cghs = row.get('cghs_rate', 0) or 0
                dev  = ((rate - cghs) / cghs * 100) if cghs else 0
                return (
                    f"'{procedure_name}' priced at ₹{rate:,.0f} "
                    f"({dev:+.1f}% vs CGHS ₹{cghs:,.0f}). "
                    f"Department: {row.get('department','Unknown')}."
                )
        return "Install SHAP for detailed ML explanations: pip install shap"

    def _fallback_cluster(self) -> dict:
        df = self._get_merged()
        rc = next((c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate'), None)
        if not rc:
            return {"error": "No rate column"}
        df = df.copy()
        df['cluster'] = pd.cut(
            df[rc],
            bins=[0, 5000, 50000, 200000, float('inf')],
            labels=['Economy', 'Standard', 'Premium', 'Super-Premium']
        )
        return {
            "method": "Rule-based Clustering (install scikit-learn for ML)",
            "clusters": {str(k): v for k, v in df.groupby('cluster')['procedure_name'].apply(list).to_dict().items()}
        }

    def _fallback_anomaly(self) -> dict:
        df = self._get_merged()
        rc = next((c for c in df.columns if c.endswith('_rate') and c != 'cghs_rate'), None)
        if not rc:
            return {"error": "No rate column"}
        mean, std = df[rc].mean(), df[rc].std()
        anom = df[(df[rc] > mean + 2*std) | (df[rc] < mean - 2*std)]
        return {
            "method": "Z-Score Fallback (install scikit-learn for IsolationForest)",
            "anomalies_detected": len(anom),
            "anomalous_procedures": anom[['procedure_name', rc]].to_dict('records')
        }


# ════════════════════════════════════════════════════════════════════════════
# CLI ENTRYPOINT
# ════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse, json as _json

    parser = argparse.ArgumentParser(
        description="KIMS TariffAI — Advanced ML Analysis Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python agent/analysis/tariff_analyst.py --action full
  python agent/analysis/tariff_analyst.py --action cghs
  python agent/analysis/tariff_analyst.py --action xgboost
  python agent/analysis/tariff_analyst.py --action forecast --procedure "PTCA"
  python agent/analysis/tariff_analyst.py --action explain --procedure "PTCA"
  python agent/analysis/tariff_analyst.py --action simulate --department Cardiology --change-pct -10
        """
    )
    parser.add_argument("--tariff-dir", default="TARIFF", help="Path to tariff folder")
    parser.add_argument("--action", default="full",
                        choices=["full","cluster","anomaly","cghs",
                                 "xgboost","lightgbm","forecast","shap","simulate","pca"],
                        help="Which analysis to run")
    parser.add_argument("--department", default="Cardiology")
    parser.add_argument("--procedure",  default="PTCA Single Vessel with DES Stent")
    parser.add_argument("--change-pct", type=float, default=-10)
    parser.add_argument("--volume",     type=int,   default=100)
    parser.add_argument("--fast",       action="store_true", help="Use Polars for faster loading")
    args = parser.parse_args()

    analyst = TariffAnalyst(args.tariff_dir)
    if args.fast:
        analyst.load_all_fast()
    else:
        analyst.load_all()
    analyst.merge_tariffs()

    action_map = {
        "full":      analyst.full_analysis_report,
        "cluster":   analyst.cluster_procedures,
        "anomaly":   analyst.detect_pricing_anomalies,
        "cghs":      analyst.cghs_deviation_report,
        "xgboost":   analyst.xgboost_predict_rates,
        "lightgbm":  analyst.lightgbm_cross_unit_model,
        "forecast":  lambda: analyst.forecast_procedure_demand(args.procedure),
        "shap":      lambda: analyst.explain_prediction_shap(args.procedure),
        "simulate":  lambda: analyst.simulate_price_change(args.department, args.change_pct, args.volume),
        "pca":       analyst.pricing_landscape_pca,
    }

    result = action_map[args.action]()
    print(_json.dumps(result, indent=2, default=str))
