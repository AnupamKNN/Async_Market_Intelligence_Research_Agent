import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Check,
  ChevronRight,
  Database,
  FileBarChart,
  Globe2,
  Image as ImageIcon,
  Layers3,
  Menu,
  MessageSquareText,
  Palette,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
  Workflow,
  X,
  Zap,
} from "lucide-react";

import "./LandingPage.css";

const productFeatures = [
  {
    icon: MessageSquareText,
    eyebrow: "NATURAL-LANGUAGE WORKFLOWS",
    title: "Start with the question, not the chart.",
    description:
      "Describe the business question or dashboard you have in mind. MarketLens AI turns the request into a structured workflow for analysis and visualization.",
    bullets: ["Prompt-led research and analysis", "Generated KPI cards and visualizations", "A workspace that keeps the work together"],
  },
  {
    icon: Database,
    eyebrow: "DATASET-GROUNDED ANALYTICS",
    title: "Work with the data that matters.",
    description:
      "Bring your own CSV or Excel data, or explore the retail analytics available in the workspace. Keep analysis tied to the selected dataset and its fields.",
    bullets: ["CSV and XLSX uploads", "Trends, comparisons and segmentation", "Interactive charts with filters and drill-down"],
  },
  {
    icon: Globe2,
    eyebrow: "RESEARCH AND MARKET CONTEXT",
    title: "Go beyond the numbers in one file.",
    description:
      "Combine dataset analysis with customer sentiment, economic context and external research to investigate the forces behind a result.",
    bullets: ["Retail and customer-sentiment insights", "Economic indicators and market context", "Research findings with source references"],
  },
];

const workflowSteps = [
  {
    number: "01",
    title: "Bring your context",
    description: "Choose a dataset, use available retail data or start with a market research question.",
    icon: Database,
  },
  {
    number: "02",
    title: "Describe the outcome",
    description: "Explain the analysis or dashboard you want in plain language. Add a reference image for visual direction.",
    icon: MessageSquareText,
  },
  {
    number: "03",
    title: "Let the workflow work",
    description: "The system coordinates the relevant research, data analysis and dashboard-building steps.",
    icon: Workflow,
  },
  {
    number: "04",
    title: "Explore and refine",
    description: "Interact with charts, refine the result and save dashboards for your next session.",
    icon: SlidersHorizontal,
  },
];

const sampleBars = [36, 48, 43, 62, 54, 74, 65, 84, 69, 96, 78, 100];

function Brand() {
  return (
    <Link className="mlp-brand" to="/" aria-label="MarketLens AI home">
      <span className="mlp-brand-mark" aria-hidden="true">
        <Search size={19} strokeWidth={2.2} />
        <TrendingUp className="mlp-brand-trend" size={10} strokeWidth={2.5} />
      </span>
      <span className="mlp-brand-name">
        <strong>MarketLens <i>AI</i></strong>
        <small>MARKET INTELLIGENCE</small>
      </span>
    </Link>
  );
}

function DashboardPreview() {
  return (
    <div className="mlp-preview-stage" aria-label="Illustrative preview of a generated MarketLens AI dashboard">
      <div className="mlp-preview-aura" />
      <div className="mlp-preview-orbit mlp-preview-orbit-one" />
      <div className="mlp-preview-orbit mlp-preview-orbit-two" />

      <div className="mlp-dashboard-window">
        <div className="mlp-window-bar">
          <div className="mlp-window-controls" aria-hidden="true"><i /><i /><i /></div>
          <span className="mlp-window-brand"><span className="mlp-window-brand-mark"><Search size={10} /></span> MARKETLENS AI <b>/</b> WORKSPACE</span>
          <span className="mlp-window-demo">SAMPLE WORKSPACE</span>
        </div>

        <div className="mlp-window-layout">
          <aside className="mlp-window-rail" aria-hidden="true">
            <span className="is-active"><Layers3 size={15} /></span>
            <span><BarChart3 size={15} /></span>
            <span><Globe2 size={15} /></span>
            <span><Database size={15} /></span>
            <span className="mlp-rail-bottom"><SlidersHorizontal size={15} /></span>
          </aside>

          <div className="mlp-window-main">
            <div className="mlp-window-heading">
              <div>
                <span className="mlp-window-kicker">GENERATED DASHBOARD <i /></span>
                <h3>Retail performance</h3>
                <p>Sales overview · Sample data</p>
              </div>
              <span className="mlp-window-range">Last 12 months <ChevronRight size={11} /></span>
            </div>

            <div className="mlp-prompt-chip">
              <span><Sparkles size={12} /></span>
              <p>Show monthly sales trends, category mix and key changes.</p>
              <small>Prompt</small>
            </div>

            <div className="mlp-kpi-grid">
              <div className="mlp-kpi-card"><span>NET SALES</span><strong>₹24.8L</strong><small><TrendingUp size={10} /> 12.6% <i>vs prior period</i></small></div>
              <div className="mlp-kpi-card"><span>ORDERS</span><strong>1,284</strong><small><TrendingUp size={10} /> 8.2% <i>vs prior period</i></small></div>
              <div className="mlp-kpi-card"><span>AVG. ORDER</span><strong>₹1,932</strong><small className="mlp-kpi-neutral">Sample metric</small></div>
            </div>

            <div className="mlp-dashboard-lower">
              <div className="mlp-sales-card">
                <div className="mlp-card-heading"><span>Sales over time</span><small>Illustrative</small></div>
                <div className="mlp-sales-chart">
                  <div className="mlp-chart-guides"><i /><i /><i /><i /></div>
                  <div className="mlp-sales-bars" aria-hidden="true">
                    {sampleBars.map((height, index) => <i key={`${height}-${index}`} style={{ height: `${height}%` }} className={index === 9 ? "is-highlight" : ""} />)}
                  </div>
                </div>
                <div className="mlp-sales-axis"><span>JAN</span><span>APR</span><span>JUL</span><span>OCT</span><span>DEC</span></div>
              </div>

              <div className="mlp-mix-card">
                <div className="mlp-card-heading"><span>Category mix</span><small>By sales</small></div>
                <div className="mlp-donut-wrap"><div className="mlp-donut"><div><strong>4</strong><small>groups</small></div></div></div>
                <div className="mlp-legend"><span><i className="mlp-legend-cyan" /> Electronics</span><span><i className="mlp-legend-violet" /> Lifestyle</span><span><i className="mlp-legend-amber" /> Home</span></div>
              </div>
            </div>

            <div className="mlp-window-insight"><span><Sparkles size={12} /></span><p><b>Analysis note</b> Category contribution and monthly movement are ready to explore.</p><small>INSIGHT</small></div>
          </div>
        </div>
      </div>

      <div className="mlp-preview-float mlp-preview-float-style">
        <span className="mlp-float-icon"><Palette size={15} /></span>
        <span><b>Reference style applied</b><small>Palette · spacing · chart theme</small></span>
        <span className="mlp-style-dots"><i /><i /><i /><i /></span>
      </div>
      <div className="mlp-preview-float mlp-preview-float-data">
        <span className="mlp-float-check"><Check size={14} /></span>
        <span><b>Grounded in your data</b><small>Interactive dashboard preview</small></span>
      </div>
    </div>
  );
}

function ReferenceStylePreview() {
  return (
    <div className="mlp-style-visual" aria-label="Illustration of reference-image-guided dashboard styling">
      <div className="mlp-style-reference-card">
        <div className="mlp-style-ref-art">
          <div className="mlp-ref-art-glow" />
          <span className="mlp-ref-art-line mlp-ref-line-one" />
          <span className="mlp-ref-art-line mlp-ref-line-two" />
          <span className="mlp-ref-art-orb" />
          <span className="mlp-ref-art-caption">VISUAL REFERENCE</span>
        </div>
        <div className="mlp-style-ref-info">
          <div><ImageIcon size={14} /><span>Reference image</span></div>
          <small>Guides the dashboard's visual design</small>
          <div className="mlp-style-swatches"><i /><i /><i /><i /><i /></div>
        </div>
      </div>

      <div className="mlp-style-connector"><span /><i /><span /></div>

      <div className="mlp-style-output-card">
        <div className="mlp-style-output-top"><span><span className="mlp-output-mark"><Activity size={10} /></span> YOUR DASHBOARD</span><small><Check size={10} /> THEME APPLIED</small></div>
        <div className="mlp-style-output-metrics"><i /><i /><i /></div>
        <div className="mlp-style-output-chart">
          <div className="mlp-style-output-grid"><i /><i /><i /></div>
          <div>{[38, 61, 47, 76, 58, 88, 66, 95].map((height, index) => <i key={index} style={{ height: `${height}%` }} />)}</div>
        </div>
        <div className="mlp-style-output-footer"><span>COLOUR SYSTEM</span><i /><i /><i /><i /></div>
      </div>
      <div className="mlp-style-note"><Palette size={13} /><span>Design changes. Your data stays grounded.</span></div>
    </div>
  );
}

export default function LandingPage() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  function closeMobileMenu() {
    setMobileMenuOpen(false);
  }

  return (
    <div className="mlp-page" id="top">
      <header className="mlp-header">
        <div className="mlp-header-inner">
          <Brand />
          <nav className={`mlp-nav ${mobileMenuOpen ? "is-open" : ""}`} aria-label="Main navigation">
            <a href="#product" onClick={closeMobileMenu}>Product</a>
            <a href="#capabilities" onClick={closeMobileMenu}>Capabilities</a>
            <a href="#workflow" onClick={closeMobileMenu}>How it works</a>
            <a href="#visual-style" onClick={closeMobileMenu}>Visual styling</a>
            <div className="mlp-mobile-actions">
              <Link to="/login" className="mlp-mobile-login" onClick={closeMobileMenu}>Log in</Link>
              <Link to="/signup" className="mlp-button mlp-button-primary" onClick={closeMobileMenu}>Create workspace <ArrowUpRight size={15} /></Link>
            </div>
          </nav>
          <div className="mlp-header-actions">
            <Link to="/login" className="mlp-login-link">Log in</Link>
            <Link to="/signup" className="mlp-button mlp-button-primary">Get started <ArrowUpRight size={15} /></Link>
          </div>
          <button type="button" className="mlp-menu-toggle" aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"} aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen((open) => !open)}>
            {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </header>

      <main>
        <section className="mlp-hero" id="product">
          <div className="mlp-hero-grid" />
          <div className="mlp-hero-glow mlp-hero-glow-one" />
          <div className="mlp-hero-glow mlp-hero-glow-two" />
          <div className="mlp-hero-inner">
            <div className="mlp-hero-copy">
              <div className="mlp-eyebrow"><span className="mlp-eyebrow-dot" /> MARKET INTELLIGENCE & ANALYTICS COPILOT</div>
              <h1>Turn market questions into <span>decisions you can see.</span></h1>
              <p className="mlp-hero-description">Bring your datasets, customer signals and external research into one AI-powered workspace. Ask in natural language, uncover the story in your data and generate interactive dashboards built around the way you work.</p>
              <div className="mlp-hero-actions">
                <Link to="/signup" className="mlp-button mlp-button-primary mlp-button-large">Build your first dashboard <ArrowUpRight size={17} /></Link>
                <a href="#capabilities" className="mlp-button mlp-button-quiet mlp-button-large">Explore the platform <ArrowRight size={16} /></a>
              </div>
              <div className="mlp-hero-points"><span><Check size={14} /> Work with your data</span><span><Check size={14} /> Generate with prompts</span><span><Check size={14} /> Style with references</span></div>
              <div className="mlp-hero-caption"><span className="mlp-caption-rule" /> RESEARCH. ANALYZE. VISUALIZE. DECIDE.</div>
            </div>
            <div className="mlp-hero-product"><DashboardPreview /></div>
          </div>
          <div className="mlp-hero-bottom"><span>ONE WORKSPACE</span><i /><span>CONNECTED RESEARCH</span><i /><span>INTERACTIVE ANALYTICS</span><i /><span>GENERATED DASHBOARDS</span></div>
        </section>

        <section className="mlp-proof-strip" aria-label="Platform capabilities">
          <div className="mlp-proof-inner">
            <div><span className="mlp-proof-icon"><MessageSquareText size={17} /></span><span><b>Ask naturally</b><small>Describe what you need</small></span></div>
            <div><span className="mlp-proof-icon"><Database size={17} /></span><span><b>Analyze your data</b><small>Keep insights grounded</small></span></div>
            <div><span className="mlp-proof-icon"><BarChart3 size={17} /></span><span><b>Build dashboards</b><small>Explore every visual</small></span></div>
            <div><span className="mlp-proof-icon"><Palette size={17} /></span><span><b>Make it yours</b><small>Guide the visual style</small></span></div>
          </div>
        </section>

        <section className="mlp-section mlp-capabilities" id="capabilities">
          <div className="mlp-section-heading">
            <div><span className="mlp-section-eyebrow">ONE CONNECTED WORKSPACE</span><h2>Everything behind a better business decision. <span>In one place.</span></h2></div>
            <p>Move from scattered information to a clearer view of what is happening, why it matters and where to look next.</p>
          </div>
          <div className="mlp-feature-list">
            {productFeatures.map((feature, index) => {
              const Icon = feature.icon;
              return (
                <article className="mlp-feature-card" key={feature.eyebrow}>
                  <div className="mlp-feature-card-top"><span className="mlp-feature-icon"><Icon size={20} /></span><span>0{index + 1}</span></div>
                  <span className="mlp-feature-eyebrow">{feature.eyebrow}</span>
                  <h3>{feature.title}</h3>
                  <p>{feature.description}</p>
                  <ul>{feature.bullets.map((bullet) => <li key={bullet}><Check size={13} />{bullet}</li>)}</ul>
                </article>
              );
            })}
          </div>
        </section>

        <section className="mlp-style-section" id="visual-style">
          <div className="mlp-style-inner">
            <div className="mlp-style-copy">
              <span className="mlp-section-eyebrow mlp-eyebrow-light">A DASHBOARD THAT LOOKS LIKE YOUR IDEA</span>
              <h2>Bring a reference. <span>Make the dashboard yours.</span></h2>
              <p>Upload an image that captures the visual direction you like. MarketLens AI can use it to guide the dashboard's palette, typography, spacing, surfaces and chart styling.</p>
              <div className="mlp-style-points">
                <div><span><Check size={14} /></span><p><b>Capture the visual language</b><small>Use a dashboard, report or design image as inspiration.</small></p></div>
                <div><span><Check size={14} /></span><p><b>Apply a coherent theme</b><small>Carry the chosen look across cards, charts and layout.</small></p></div>
                <div><span><ShieldCheck size={14} /></span><p><b>Keep analysis independent</b><small>The reference guides presentation—not your data or calculations.</small></p></div>
              </div>
              <Link to="/signup" className="mlp-link-light">Create a dashboard <ArrowUpRight size={16} /></Link>
            </div>
            <ReferenceStylePreview />
          </div>
        </section>

        <section className="mlp-section mlp-workflow-section" id="workflow">
          <div className="mlp-section-heading mlp-workflow-heading">
            <div><span className="mlp-section-eyebrow">FROM QUESTION TO EXPLORATION</span><h2>A clear path from <span>prompt to insight.</span></h2></div>
            <p>You stay in control of the question and the data. The workflow coordinates the steps between them.</p>
          </div>
          <div className="mlp-workflow-grid">
            {workflowSteps.map((step) => {
              const Icon = step.icon;
              return <article className="mlp-workflow-step" key={step.number}><div className="mlp-workflow-step-head"><span>{step.number}</span><Icon size={19} /></div><h3>{step.title}</h3><p>{step.description}</p></article>;
            })}
          </div>
          <div className="mlp-workflow-note"><Zap size={15} /><span>Use natural language to refine the result as your questions evolve.</span></div>
        </section>

        <section className="mlp-research-section">
          <div className="mlp-research-inner">
            <div className="mlp-research-art" aria-hidden="true">
              <div className="mlp-research-orbit mlp-research-orbit-a" /><div className="mlp-research-orbit mlp-research-orbit-b" />
              <div className="mlp-research-core"><Search size={27} /><b>MarketLens</b><small>RESEARCH COPILOT</small></div>
              <span className="mlp-research-node mlp-research-node-a"><Database size={17} /></span><span className="mlp-research-node mlp-research-node-b"><Globe2 size={17} /></span><span className="mlp-research-node mlp-research-node-c"><MessageSquareText size={17} /></span><span className="mlp-research-node mlp-research-node-d"><BarChart3 size={17} /></span>
            </div>
            <div className="mlp-research-copy">
              <span className="mlp-section-eyebrow mlp-eyebrow-light">ANALYSIS WITH CONTEXT</span>
              <h2>Not just another chatbot. <span>A workspace for the work behind the answer.</span></h2>
              <p>MarketLens AI brings quantitative analysis and research into the same journey—so you can investigate a business question from multiple angles without losing sight of the evidence.</p>
              <div className="mlp-research-tags"><span><FileBarChart size={14} /> Structured reports</span><span><Globe2 size={14} /> External sources</span><span><ShieldCheck size={14} /> Grounded analysis</span></div>
              <Link to="/signup" className="mlp-link-light">Explore MarketLens AI <ArrowUpRight size={16} /></Link>
            </div>
          </div>
        </section>

        <section className="mlp-section mlp-control-section">
          <div className="mlp-control-card">
            <div className="mlp-control-icon"><ShieldCheck size={22} /></div>
            <div className="mlp-control-copy"><span className="mlp-section-eyebrow">YOUR WORKSPACE, YOUR MODEL CHOICE</span><h2>Bring your AI provider. <span>Choose how you work.</span></h2><p>Configure supported OpenAI and Groq providers with your own credentials, or connect a local Ollama model from your settings.</p></div>
            <Link to="/signup" className="mlp-button mlp-button-primary">Get started <ArrowUpRight size={16} /></Link>
          </div>
        </section>

        <section className="mlp-final-cta">
          <div className="mlp-final-cta-glow" />
          <div className="mlp-final-cta-inner"><span className="mlp-section-eyebrow mlp-eyebrow-light">MAKE YOUR NEXT QUESTION COUNT</span><h2>See what your data <span>is trying to tell you.</span></h2><p>Bring your question, your dataset and your visual direction. Start building a clearer picture with MarketLens AI.</p><Link to="/signup" className="mlp-button mlp-button-primary mlp-button-large">Create your workspace <ArrowUpRight size={17} /></Link><small>No fabricated customer claims. Just a workspace ready for your analysis.</small></div>
        </section>
      </main>

      <footer className="mlp-footer">
        <div className="mlp-footer-main"><Brand /><p>Research. Analyze. Visualize. Decide.</p><Link to="/login" className="mlp-footer-login">Sign in to your workspace <ArrowUpRight size={14} /></Link></div>
        <div className="mlp-footer-bottom"><span>© {new Date().getFullYear()} MarketLens AI</span><span>Market Intelligence & Analytics Copilot</span><a href="#top">Back to top ↑</a></div>
      </footer>
    </div>
  );
}
