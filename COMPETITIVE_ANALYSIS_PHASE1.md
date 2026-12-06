# Competitive Product Analysis – VDP | Phase 1 Implementation Guide

## Summary of Changes

### New Files Created
- **[competitive_analysis.py](competitive_analysis.py)** - Core competitive analysis data extraction, taxonomy, feature extraction, and comparison logic
- **[tests/test_competitive_analysis.py](tests/test_competitive_analysis.py)** - Unit tests validating the data contract

### Modified Files
- **[app.py](app.py)** - Added new "Competitive Analysis" tab; integrated feature entry form and dataset output

## Architecture Overview

### Core Data Model

The competitive analysis works with a machine-readable dataset structure:

```python
{
    "source_product": "APM Print",
    "products": [
        {"name": "APM Print", "type": "source"},
        {"name": "EFI", "type": "competitor"},
        ...
    ],
    "categories": [
        {"name": "Variable Data / Personalization", "description": "..."},
        ...
    ],
    "feature_rows": [
        {
            "product": "APM Print",
            "feature": "Dynamic text personalization",
            "category": "Variable Data / Personalization",
            "status": "Supported",                      # One of: Supported, Partially Supported, Not Supported, Not Found, Unknown
            "description": "Supports personalized text replacement",
            "evidence": "Official documentation states...",
            "source_type": "document",                 # document | url
            "confidence": "High",                      # High | Medium | Low | Unknown
            "notes": "...",
            "evidence_status": "Confirmed"             # Confirmed | Secondary evidence | Not found | Not enough evidence
        },
        ...
    ],
    "comparisons": [
        {
            "feature": "Dynamic text personalization",
            "category": "Variable Data / Personalization",
            "source_product": "APM Print",
            "source_status": "Supported",
            "competitor_statuses": ["Supported", "Supported", ...],
            "functional_gap": False,                   # True if competitors support but source doesn't
            "depth_gap": False,                        # True if competitors have more mature implementation
            "evidence_gap": False,                     # True if insufficient evidence for comparison
            "analysis": "...",
            "recommendation": "..."
        },
        ...
    ]
}
```

### Functional Taxonomy (Extensible)

**Default categories** include:

1. Data Integration & Data Management
2. Variable Data / Personalization
3. Template Management
4. Layout Design
5. Graphic Design / Editing
6. Workflow & Automation
7. Data Mapping
8. Import / Export
9. Output Management
10. Printing
11. Preview
12. Color Management
13. Variable Images / Graphics
14. Rules / Conditional Logic
15. Database Connectivity
16. APIs / Integrations
17. Platform / OS Support
18. Scalability / Performance
19. Security
20. Administration
21. Monitoring
22. Reporting
23. Versioning
24. Collaboration
25. Other

Users can add custom categories via the form.

### Capability Status Values

- **Supported** — Official documentation or strong technical evidence confirms the feature.
- **Partially Supported** — The feature exists but with limitations or incomplete coverage.
- **Not Supported** — An explicit statement that the feature is not available.
- **Not Found** — The available evidence does not indicate the feature exists (not the same as "Not Supported").
- **Unknown** — Evidence is missing or insufficient to determine status.

### Evidence Quality

- **Confirmed** — Directly from official documentation or strong technical evidence.
- **Secondary evidence** — Supported by credible secondary sources or indirect evidence.
- **Not found** — The feature is not mentioned in available evidence.
- **Not enough evidence** — Evidence is weak or incomplete.

---

## User Workflow

### Step 1: Start Competitive Analysis

Navigate to the **Competitive Analysis** tab in the app.

### Step 2: Define Products

- **Source Product**: Enter your product name (e.g., "APM Print")
- **Source Description**: Optional description of the source product
- **Competitors**: List competitor names (one per line), e.g.:
  ```
  EFI
  PlanetPress
  PrintShop Mail
  ```

### Step 3: Configure Taxonomy

Leave as default to use the built-in 25 categories, or customize by adding your own (one per line).

### Step 4: Provide Evidence for Each Product

For each product (source + competitors):

- **Documents**: Upload `.txt`, `.pdf`, or `.docx` files containing:
  - Product documentation
  - User manuals
  - Technical specifications
  - Feature lists
  - Brochures
  - Release notes
  - Internal research
  
- **URLs**: Provide URLs to product websites or documentation pages (one per line)

**Important**: 
- The system extracts only capabilities directly supported by the provided evidence.
- If evidence is missing, the status will be marked as "Not Found" or "Unknown"—not as "Not Supported".

### Step 5: Build the Structured Dataset

Click **"Build structured dataset"**.

The system will:
1. Load all documents and URLs for each product
2. Extract capabilities using the Ollama local LLM
3. Normalize extracted capabilities to the standard taxonomy
4. Organize data into machine-readable structured format
5. Compare products systematically
6. Identify functional gaps, depth gaps, and evidence gaps

### Step 6: Review and Export

The app displays:

1. **Dataset Summary** — List of products analyzed
2. **Capability Rows** — Individual extracted features with evidence
3. **Competitive Comparison** — Feature-by-feature comparison across products
4. **JSON Export** — Download the complete structured dataset for Phase 2 dashboards

---

## Key Design Principles

### Evidence-Based Analysis

- **Every claim is traceable** — All extracted capabilities include source, evidence, and confidence level.
- **No hallucination** — If evidence is missing, we mark it as "Not Found", never as "Not Supported".
- **Clear distinction** — Facts (evidence), analysis (interpretation), and recommendations are kept separate.

### Realistic Business Process

- Mimics actual competitive intelligence workflows in product/PMO teams.
- Based on documented sources, not assumptions.
- Distinguishes between:
  - **Functional gaps** — Competitors have features we don't
  - **Depth/maturity gaps** — Competitors have more advanced implementations
  - **Evidence gaps** — Insufficient information to compare

### Modular & Extensible

- Taxonomy can be extended without schema change.
- Feature extraction and comparison logic can be improved independently.
- Dataset format supports future Phase 2 features (dashboards, filtering, exports).

---

## Technical Implementation

### Core Functions

#### `build_taxonomy(custom_categories)`
Merges default categories with user-defined ones.

#### `extract_capability_rows(product_name, documents, urls, categories, model_name)`
Extracts structured capability data from documents and URLs for a single product using the Ollama local LLM.

#### `compare_capability_rows(rows, source_product)`
Compares a set of feature rows across products, identifies gaps.

#### `build_competitive_dataset(...)`
Orchestrates the full pipeline: builds taxonomy, extracts capabilities, normalizes, compares, returns structured result.

### Normalization Rules

- **Status values** normalized to standard list (Supported, Partially Supported, Not Supported, Not Found, Unknown)
- **Confidence levels** normalized (High, Medium, Low, Unknown)
- **Evidence status** normalized (Confirmed, Secondary evidence, Not found, Not enough evidence)
- **Source type** tracked (document or url)
- **Categories** validated against taxonomy; unmapped categories tagged as "Other"

### Validation

Unit tests cover:
- Taxonomy construction and merging
- Status normalization
- Gap detection (functional, depth, evidence)
- Dataset structure and schema

Run tests with:
```bash
pytest -q tests/test_competitive_analysis.py
```

---

## Local Testing Example

### Quick Start Scenario

**Goal**: Compare "APM Print" (source) vs "EFI" and "PlanetPress" (competitors) on Variable Data features.

#### 1. Create Sample Documents

**File: `sample_data/apm_print_docs.txt`**
```
APM Print - Product Overview

Core Capabilities:
- Dynamic text personalization based on variable data
- Template management with drag-and-drop designer
- Integration with PostgreSQL, MySQL databases
- PDF and direct-to-print output
- Color output supported
- Support for Windows and Linux

Limitations:
- Color management features are basic (no advanced calibration)
- Rule-based conditional logic limited to simple if/then statements
```

**File: `sample_data/efi_docs.txt`**
```
EFI ProductSuiteTM

Features:
- Advanced variable data support including graphics, text, and images
- Professional template library with 500+ pre-built templates
- Advanced color calibration and management
- Integration with Oracle, SQL Server, PostgreSQL
- Multi-format output: PDF, JPG, TIFF, direct-to-press
- Workflow automation with rules engine
- Cross-platform: Windows, Linux, macOS
- Advanced preview with WYSIWYG editor
```

**File: `sample_data/planetpress_docs.txt`**
```
PlanetPress by Pitney Bowes

Capabilities:
- Variable data / personalization engine
- Template design with graphic design tools
- Supports multiple output formats
- Limited color management
- Database connectivity: Oracle, SQL Server (not PostgreSQL)
- Windows-only platform support
- Rule-based logic for conditional output
- No advanced graphic variable support
```

#### 2. Start the App

```bash
streamlit run app.py
```

#### 3. Log In

Create or use test account.

#### 4. Navigate to Competitive Analysis Tab

#### 5. Fill in the Form

**Source Product:**
```
APM Print
```

**Competitors:**
```
EFI
PlanetPress
```

**Functional Categories:**
Leave as default (or customize as needed).

#### 6. Upload Evidence for Each Product

**For APM Print:**
- Upload `sample_data/apm_print_docs.txt`

**For EFI:**
- Upload `sample_data/efi_docs.txt`

**For PlanetPress:**
- Upload `sample_data/planetpress_docs.txt`

#### 7. Click "Build Structured Dataset"

The system will extract and compare capabilities.

#### 8. Review Results

Expected findings:

| Feature | APM Print | EFI | PlanetPress | Gap |
|---------|-----------|-----|-------------|-----|
| Variable Data / Text | Supported | Supported | Supported | None |
| Variable Data / Graphics | Not Found | Supported | Not Found | Functional gap for APM Print |
| Advanced Color Management | Not Found | Supported | Partially Supported | Functional gap for APM Print |
| Color Calibration | Not Found | Supported | Not Found | Functional gap for APM Print |
| Template Management | Supported | Supported | Supported | None |
| Platform / OS Support | Partially Supported (Win/Linux) | Supported (Win/Linux/Mac) | Partially Supported (Win only) | Depth gap for PlanetPress |
| Database Connectivity | Supported | Supported | Partially Supported (missing PostgreSQL) | Functional gap for PlanetPress |

#### 9. Download Dataset

Export as JSON for use in Phase 2 dashboards.

---

## What's NOT Yet Implemented (Phase 2)

- Dashboard visualizations (KPI cards, heatmaps, comparison matrices)
- Interactive filtering by category, product, or confidence
- Competitive scoring or ranking formulas
- Report generation and PDF export
- Timeline tracking of competitive changes
- Collaboration/comment features
- Integration with external data sources (web scraping beyond manual URLs)

These will be added in Phase 2 when the core dataset structure is validated.

---

## Troubleshooting

### "Ollama is not running"

Ensure Ollama is started:
```bash
ollama serve
```

In another terminal, test:
```bash
ollama run mistral "Hello"
```

### "No capability rows were extracted"

- Verify documents uploaded successfully
- Check that documents contain relevant product information
- Consider that the LLM may need more explicit feature descriptions
- Review the raw document content to ensure it's readable

### "Status is 'Not Found' for everything"

This is correct behavior if:
- The documents don't describe the feature
- The feature is described too vaguely for the LLM to extract

The system will not invent capabilities.

---

## Next Steps

- Test locally with the sample scenario above
- Adjust LLM prompt in `extract_capability_rows()` if extraction needs tuning
- Validate dataset structure against business needs
- Begin Phase 2 implementation (dashboards, visualizations, filtering)
