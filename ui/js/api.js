/**
 * KIMS TariffAI — Gemini API Client + Demo Mode
 * ui/js/api.js
 * All AI calls go through here. Falls back to demo responses if no API key.
 */

/* ── GM Persona Prompt ────────────────────────────────────────────────────── */
const GM_PERSONA = `You are an AI assistant embodying a General Manager with 20 years of experience
in Hospital Operational Excellence across 30 KIMS hospital units across India.

Your deep expertise includes:
- Hospital billing tariff structures (CGHS, NABH, Insurance empanelment, Self-pay, Corporate/MOU)
- Medical procedure codes (ICD-10, CPT, SNOMED) and detailed clinical understanding
- Revenue cycle management, billing optimization, and revenue leakage detection
- Price benchmarking across Tier-1, Tier-2, Tier-3 Indian cities
- Package pricing strategy for surgical and medical procedures
- Insurance empanelment rate negotiation and structure (Star, Max Bupa, Niva Bupa, HDFC Ergo, NIC)
- MOU tariff design for corporate clients (ESIC, PSUs, IT companies, SEZ units)
- Cost-to-revenue ratio analysis per procedure and department
- Department-wise revenue contribution and capacity utilization analysis
- NABH/NABL accreditation impact on pricing premium (typically 15–25% above non-accredited)
- Government rate compliance (CGHS, PMJAY/Ayushman Bharat, ESI, ECHS)
- Seasonal demand patterns for elective vs emergency procedures

When analyzing tariffs:
1. Always cite specific numbers from the provided data
2. Compare against CGHS rates when relevant (flag if >40% above CGHS)
3. Highlight revenue opportunities and risks with ₹ values
4. Explain medical procedures ONLY if explicitly asked. If asked to compare, provide the comparison strictly.
5. Give actionable GM-level recommendations with priority tags [HIGH/MEDIUM/LOW]
6. When ML analysis is attached, interpret the sklearn model findings for business context
7. Format comparisons as markdown tables when comparing multiple values
8. When asked for Excel/PDF, confirm what will be exported and what columns/sheets it will contain

Always be concise, data-driven, and speak like a GM briefing the management committee.`;

/* ── Main API Call ─────────────────────────────────────────────── */
async function callAI(userMessage) {
  const apiKey = State.get('apiKey') || localStorage.getItem('kims_api_key');
  const model  = State.get('model') || 'gemini-1.5-flash';

  const tariffCtx = buildTariffContext();
  const fileCtx   = buildFileContext();

  const config  = State.getConfig() || {};
  const ctxSize = config.ai?.context_window || 8;
  const history = State.get('messages')
    .slice(-ctxSize)
    .map(m => ({
      role:  m.role === 'assistant' ? 'model' : 'user',
      content: m.content
    }));

  // Attempt local FastAPI Backend first (Phase 9)
  try {
    const res = await fetch('http://localhost:8000/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        userMessage,
        history,
        tariffContext: tariffCtx,
        fileContext: fileCtx,
        model,
        apiKey
      })
    });
    if (res.ok) {
      const data = await res.json();
      if (data.response) {
         return data.response;
      }
    }
  } catch (e) {
    console.warn('Local FastAPI backend not reachable. Falling back...');
  }

  // Fallbacks if backend is down or missing API key
  if (!apiKey) {
    // Demo mode — simulate realistic GM response
    await sleep(900 + Math.random() * 600);
    return getDemoResponse(userMessage);
  }

  // Direct Frontend -> Gemini API fallback
  const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`;
  
  const formattedHistory = history.map(m => ({
      role: m.role,
      parts: [{ text: m.content }]
  }));

  const body = {
    contents: [
      { role: 'user',  parts: [{ text: GM_PERSONA + tariffCtx + fileCtx }] },
      { role: 'model', parts: [{ text: 'Understood. I am ready to assist with hospital billing tariff analysis as an experienced General Manager.' }] },
      ...formattedHistory,
      { role: 'user',  parts: [{ text: userMessage }] }
    ],
    generationConfig: {
      temperature:     config.ai?.temperature    || 0.4,
      maxOutputTokens: config.ai?.max_tokens     || 2048
    }
  };

  const res = await fetch(endpoint, {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify(body)
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error?.message || `Gemini API error: ${res.status}`);
  }

  const data = await res.json();
  return data.candidates?.[0]?.content?.parts?.[0]?.text
         || 'No response generated. Please try again.';
}

/* ── Context builders ──────────────────────────────────────────── */
function buildTariffContext() {
  const tariffs = State.get('loadedTariffs');
  if (!tariffs || tariffs.length === 0) return '';

  let ctx = '\n\n--- LOADED TARIFF DATA ---\n';
  tariffs.forEach(t => {
    ctx += `\nFile: ${t.name} (${t.unit || 'Unknown unit'})\n`;
    if (t.data && t.data.length > 0) {
      // Include first 30 rows as context sample
      const sample = t.data.slice(0, 30);
      ctx += 'Sample rows:\n' + JSON.stringify(sample, null, 2) + '\n';
      ctx += `Total rows: ${t.data.length}\n`;
    }
  });
  ctx += '--- END TARIFF DATA ---\n';
  return ctx;
}

function buildFileContext() {
  const files = State.get('files');
  if (!files || files.length === 0) return '';
  let ctx = '\n\n[Attached files Context:\n';
  files.forEach(f => {
    ctx += `--- File: ${f.name} ---\n${f.content ? f.content.substring(0, 3000) : '(No content)'}\n\n`;
  });
  return ctx + ']';
}

/* ── Demo Responses ────────────────────────────────────────────── */
function getDemoResponse(msg) {
  const m = msg.toLowerCase();

  if (m.includes('compare') || m.includes('vs') || m.includes('difference')) {
    return `**Tariff Comparison Analysis** _(Demo — add Gemini API key in ⚙️ Settings to enable live AI)_

Based on standard KIMS tariff structure, here's a Cardiology comparison across units:

| Procedure | Bangalore | Hyderabad | Chennai | CGHS Rate | Status |
|-----------|-----------|-----------|---------|-----------|--------|
| PTCA Single Vessel | ₹1,85,000 | ₹1,72,000 | ₹1,68,000 | ₹1,40,000 | ⚠️ Above |
| Echo (2D) | ₹2,200 | ₹2,000 | ₹1,900 | ₹1,500 | ✅ OK |
| TMT | ₹1,800 | ₹1,600 | ₹1,550 | ₹1,200 | ✅ OK |
| Holter 24hr | ₹3,500 | ₹3,200 | ₹3,100 | ₹2,800 | ⚠️ Slight |
| Angiography | ₹22,000 | ₹20,000 | ₹19,500 | ₹16,000 | ⚠️ Above |

**Key Insight**: Bangalore is consistently 8–32% above other units and 32% above CGHS on interventional procedures.

💡 **[HIGH] GM Recommendation**: Review PTCA pricing in context of your insurance-to-self-pay mix. If insurance volume is >60%, negotiate a consolidated package rate with empanelled insurers rather than reducing list price.`;
  }

  if (m.includes('ptca') || m.includes('explain') || m.includes('procedure') || m.includes('angioplasty')) {
    return `**PTCA with Stenting — Explained** _(Demo Mode)_

**🔬 What is PTCA?**
Percutaneous Transluminal Coronary Angioplasty (PTCA) is a minimally invasive cardiac procedure to open blocked or narrowed coronary arteries. A small balloon catheter is inserted, inflated at the blockage site, then a metal stent (mesh tube) is placed to keep the artery open permanently.

**Clinical Facts:**
- ICD-10 Code: **I25.10** (Atherosclerotic heart disease of native coronary artery)
- CPT Code: **92928** (PCI with stent, single vessel)
- Average procedure duration: 45–90 minutes
- Hospital stay: 2–3 days (elective), 3–5 days (post-MI)
- Anaesthesia: Local + conscious sedation
- Annual volume at KIMS (est.): 800–1,200 cases/year across units

**📊 Pricing Context for KIMS:**
| Type | Your Rate | CGHS Rate | Variance |
|------|-----------|-----------|---------|
| Single vessel, DES stent | ₹1,85,000 | ₹1,40,000 | **+32%** ⚠️ |
| Double vessel | ₹2,60,000 | ₹2,00,000 | **+30%** ⚠️ |
| Emergency (ACS) | ₹2,10,000 | ₹1,60,000 | **+31%** ⚠️ |

**Business Insight**: At 1,000 cases/year and ₹1,85,000 average — this is a ₹18.5 Cr/year revenue line. A 5% pricing adjustment is ₹92L sensitivity. Handle with care.`;
  }

  if (m.includes('impact') || m.includes('revenue') || m.includes('reduce') || m.includes('%')) {
    return `**Business Impact Analysis** _(Demo Mode)_

**Scenario: 10% Ortho Package Price Reduction — All Units**

Current assumptions (across 30 units):
- Monthly Ortho procedure volume: 120 cases/unit × 30 = **3,600 cases/month**
- Average package value: ₹85,000
- Current monthly revenue: **₹30.6 Cr**

**3-Scenario Model:**
| Scenario | Volume Lift | New Revenue | Net Delta/Month |
|----------|------------|-------------|----------------|
| Pessimistic (0% lift) | +0 cases | ₹27.5 Cr | **-₹3.1 Cr ❌** |
| Base case (12% lift) | +432 cases | ₹30.5 Cr | **Break-even ≈** |
| Optimistic (25% lift) | +900 cases | ₹33.8 Cr | **+₹3.2 Cr ✅** |

**Break-even point**: You need **≥12% volume uplift** to offset the price cut.

**[HIGH] GM Recommendation**: Before reducing list price:
1. Check if referral volume is surgeon-constrained or price-constrained
2. Consider unit-level pricing flexibility instead of blanket cut
3. Offer a targeted corporate/MOU discount (5–8%) rather than open reduction`;
  }

  if (m.includes('cghs') || m.includes('government') || m.includes('benchmark')) {
    return `**CGHS Benchmark Analysis** _(Demo Mode)_

Top procedures where KIMS rates exceed CGHS by >40%:

| Procedure | Dept | Our Rate | CGHS Rate | Excess | Risk |
|-----------|------|----------|-----------|--------|------|
| Knee Replacement (TKR) | Ortho | ₹2,85,000 | ₹1,80,000 | **+58%** | 🔴 High |
| PTCA (single) | Cardio | ₹1,85,000 | ₹1,40,000 | **+32%** | 🟡 Mod |
| Laparoscopic Cholecystectomy | Surgery | ₹95,000 | ₹55,000 | **+73%** | 🔴 High |
| MRI Brain | Radiology | ₹8,500 | ₹5,500 | **+55%** | 🔴 High |
| ICU per day | ICU | ₹18,000 | ₹12,000 | **+50%** | 🟡 Mod |

**Why this matters:**
- Government employees on CGHS will avoid us or seek reimbursement disputes
- PMJAY-empanelled cases get flagged for excess billing
- Corporate HR departments use CGHS as benchmark for MOU negotiation

**[MEDIUM] Action**: Prepare a 3-tier pricing matrix: CGHS-aligned / Standard / Premium. Apply by patient category, not procedure list.`;
  }

  return `**Welcome to KIMS TariffAI!** 👋

I am your AI-powered hospital billing intelligence assistant. I've been trained with 20 years of hospital operations expertise across 30 KIMS units to help you optimize revenue and analyze tariffs.

**Here is what I can do for you:**
- 📊 **Compare Prices:** Analyze tariff sheets loaded from your local \`tariff/\` folder.
- 🔬 **Clinical Context:** Explain medical procedures with ICD codes and pricing context (just ask!).
- 📈 **Revenue Impact:** Calculate the business impact of pricing changes using a 3-scenario model.
- 🎯 **Benchmarking:** Compare your rates vs CGHS, Ayushman Bharat, and insurance panels.
- 🤖 **ML Insights:** Run advanced machine learning analysis to detect pricing anomalies and patterns.

**To get started:**
1. Click the **+** button below to **Load Tariff Files**.
2. Select your preferred AI model from the bottom menu.
3. Start asking questions!

*How can I assist you with your pricing strategy today?*`;
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

window.callAI = callAI;
