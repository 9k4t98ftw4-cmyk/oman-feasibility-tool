# AI-Enabled Techno-Economic Feasibility Assessment Tool for Industrial Projects in Oman

CHPE5412 Plant and Process Design — Semester Project (Sultan Qaboos University)

An interactive web tool (Python + Streamlit) that lets an investor evaluate the preliminary economic
viability of a manufacturing plant in Oman (Duqm, Sohar, Salalah, Muscat/Madayn or a mainland site).

## Features
| Requirement | Where in the tool |
|---|---|
| Project specification (product, capacity, location, hours, utilization, lifetime) | Inputs tab, section 1 |
| CAPEX (equipment, installation, construction, infrastructure, contingency, working capital) | Inputs tab, section 2 (factored method) |
| OPEX (raw materials, utilities, manpower, maintenance, logistics, fixed/variable) | Inputs tab, section 3 |
| Location conditions (land rent, electricity/water tariffs, gas price, incentives) | `data/locations.csv`, `data/national_parameters.csv` |
| Taxation (corporate tax, VAT recoverable/non-recoverable, customs, tax holidays) | Engine + Inputs section 5 |
| Revenue (volume, price, by-products) | Inputs section 4 |
| Financing (equity, debt, interest, discount rate, tenor) | Inputs section 5 |
| Indicators: TCI, fixed/variable OPEX, revenue, net profit, unit cost, MSP, NPV, IRR, ROI, simple/discounted payback, break-even, annual/cumulative cash flow | Results tab |
| Sensitivity (tornado + spider) and scenarios (optimistic/realistic/pessimistic) | Sensitivity & scenarios tab |
| Location comparison | Locations tab |
| AI: data assistance, scenario generation, interpretation, Q&A | AI assistant tab (Google Gemini, with offline rule-based fallback) |
| Automated downloadable report | Report tab (PDF) |
| Updateable Oman database with sources | Oman database tab + `data/*.csv` |
| Validation with two case studies + independent verification | `case_studies/`, `verification/Independent_Verification.xlsx` |

## Project structure
```
app.py                 Streamlit user interface
engine.py              Calculation engine (CAPEX, OPEX, tax, cash flows, NPV, IRR, MSP, sensitivity, scenarios, locations)
ai_assistant.py        Gemini AI integration + rule-based analyst
report.py              PDF report generator
charts.py              Charts
data/                  Oman database (CSV, each value linked to a source in sources.csv)
case_studies/          Case 1 green ammonia (Duqm), Case 2 methanol (Salalah)
verification/          Independent Excel verification (formulas) + script that builds it
```

## Run locally
```
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free on Streamlit Community Cloud
1. Create a free GitHub account and a new **public** repository.
2. Upload all files of this folder (keep the folder structure).
3. Go to share.streamlit.io, sign in with GitHub, click **Create app**, choose the repository and `app.py`.
4. (Optional, for AI) In **App settings → Secrets** add: `GEMINI_API_KEY = "your key"` (free key from aistudio.google.com).

## Updating the Oman database
Edit the CSV files in `data/` (or edit in the Oman database tab and download). Each row has a `source_id` that points to
`data/sources.csv` with the publisher, URL and access date. Tariffs, gas prices and incentives change — check them yearly.

## Key assumptions and limitations
- Preliminary (±30%) estimate; factored CAPEX method.
- Project NPV/IRR use unlevered cash flows; financing affects only equity IRR, net profit and ROI (no double counting).
- Straight-line depreciation; tax losses carried forward 5 years; interest during construction and inflation simplified.
- Case-study CAPEX, product prices and the electricity PPA price for green ammonia are illustrative assumptions.

---

# دليل التشغيل (بالعربي)

## الطريقة 1: تشغيل على جهازك (للتجربة)
1. نزّل Python من python.org (اختار "Add Python to PATH" وقت التثبيت).
2. افتح مجلد الأداة، واكتب في شريط العنوان `cmd` واضغط Enter.
3. اكتب: `pip install -r requirements.txt` وانتظر لين يخلص.
4. اكتب: `streamlit run app.py` — بتفتح الأداة في المتصفح.

## الطريقة 2: نشرها برابط مجاني (عشان الدكتور يفتحها)
1. سوّ حساب في github.com.
2. اضغط **New repository**، سمّه `oman-feasibility-tool`، واختار **Public**، واضغط **Create**.
3. اضغط **uploading an existing file** واسحب كل ملفات ومجلدات الأداة، واضغط **Commit changes**.
4. روح share.streamlit.io وسجّل دخول بحساب GitHub.
5. اضغط **Create app** ← اختار المستودع ← Main file: `app.py` ← **Deploy**.
6. بعد دقيقتين يطلع لك رابط مثل `https://oman-feasibility-tool.streamlit.app`.

## تفعيل الذكاء الاصطناعي (اختياري)
1. روح aistudio.google.com وسجّل بحساب Google، واضغط **Get API key** ← **Create API key**.
2. في Streamlit Cloud: App ← **Settings** ← **Secrets** والصق: `GEMINI_API_KEY = "المفتاح"`.
3. بدون المفتاح الأداة تشتغل عادي، والتحليل يطلع من "المحلل المدمج" (rule-based).
