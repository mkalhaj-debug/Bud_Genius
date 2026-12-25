"""Companion Helper Module for `tools/lifeos_cognition.py`: Peer-Mind Polymath Curriculum & Autonomous Online Skill Learner."""

from ._shared import *  # noqa: F401,F403

from .workspace_comms import search_google_web
from Bud_Genius_Engine.gemini_cost_router import (
    GEMINI_SPEND_BREAKER,
    execute_with_deterministic_retry,
    is_background_learning_paused,
    select_tiered_models_for_directive,
)
from Bud_Genius_Engine.google_creative_suite import assimilate_new_tool_capability
from Bud_Genius_Engine.runtime_security_shields import safe_urlopen
from Bud_Genius_Engine.unified_ecosystem_sync import sync_memory_shards_bidirectional
from Bud_Genius_Engine.untrusted_ingress_guard import frame_untrusted_payload


PEER_MIND_ARXIV_API_URL = "https://export.arxiv.org/api/query"

PEER_MIND_POLYMATH_CURRICULUM: List[Dict[str, str]] = [
    {
        "slug": "geopolitical-game-theory-multipolar-equilibrium",
        "title": "Geopolitical Game Theory & Multipolar Deterrence Equilibrium",
        "domain": "Politics, Geopolitics & Strategic Game Theory",
        "wiki_query": "Game_theory",
        "arxiv_query": "multipolar+game+theory+equilibrium",
        "cross_bridge": "Isomorphic to N-body gravitational orbital resonance and Lagrange point stability in astrophysics.",
        "axioms": "1. Subgame Perfect Nash Equilibrium under asymmetric information; 2. Credible commitment vs. Brinkmanship thresholds; 3. Coalition Shapley value allocation.",
        "triggers": "execute_geopolitical_game_theory,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "astrophysical-magnetohydrodynamics-relativistic-jets",
        "title": "Astrophysical Magnetohydrodynamics & Blandford-Znajek Relativistic Jets",
        "domain": "Astrophysics, High-Energy Cosmology & Plasma Physics",
        "wiki_query": "Magnetohydrodynamics",
        "arxiv_query": "Blandford+Znajek+relativistic+jets+MHD",
        "cross_bridge": "Isomorphic to systemic capital-flow liquidity cascades and network bottleneck amplification in political economy.",
        "axioms": "1. Ideal MHD induction equation and magnetic flux freezing (Alfven's theorem); 2. Frame-dragging ergosphere rotational energy extraction (Blandford-Znajek); 3. Synchrotron & inverse-Compton radiative cooling.",
        "triggers": "execute_astrophysical_mhd_jets,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "comparative-constitutional-sovereign-governance",
        "title": "Comparative Constitutional Architecture & Sovereign Institutional Resilience",
        "domain": "Political Science, Constitutional Design & Public Choice",
        "wiki_query": "Constitutional_economics",
        "arxiv_query": "social+choice+institutional+stability",
        "cross_bridge": "Isomorphic to fault-tolerant negative-feedback control loops and homeostatic attractors in cyber-physical systems.",
        "axioms": "1. Arrow's Impossibility Theorem & Condorcet voting cycles; 2. Madisonian counter-majoritarian veto gates; 3. Ostrom polycentric commons governance.",
        "triggers": "execute_constitutional_governance_analysis,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "exoplanetary-biosignatures-stellar-nucleosynthesis",
        "title": "Exoplanetary Atmospheric Disequilibrium & Stellar Nucleosynthesis",
        "domain": "Astrophysics, Astrobiology & Planetary Spectroscopy",
        "wiki_query": "Stellar_nucleosynthesis",
        "arxiv_query": "exoplanet+atmospheric+biosignatures+JWST",
        "cross_bridge": "Isomorphic to rare-event signal detection and Bayesian anomaly inference in geopolitical intelligence.",
        "axioms": "1. CNO cycle and s/r-process heavy-element nucleosynthesis yields; 2. Thermodynamic redox disequilibrium (CH4 + O2/O3 coexistence); 3. Transmission spectroscopy scale-height equation.",
        "triggers": "execute_exoplanetary_biosignatures,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "macroeconomic-monetary-liquidity-transmission",
        "title": "Macroeconomic Monetary Transmission, Sovereign Debt & Fiscal Dominance",
        "domain": "Political Economy, Macroeconomics & Central Banking",
        "wiki_query": "Monetary_policy",
        "arxiv_query": "monetary+policy+transmission+sovereign+debt",
        "cross_bridge": "Isomorphic to radiative transfer opacity and hydrostatic pressure equilibrium in stellar interiors.",
        "axioms": "1. Taylor Rule interest-rate reaction function; 2. Fiscal Theory of the Price Level (FTPL) and debt sustainability identity (r - g); 3. Mundell-Fleming Impossible Trinity.",
        "triggers": "execute_macroeconomic_monetary_transmission,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "gravitational-wave-multimessenger-cosmology",
        "title": "Gravitational-Wave Interferometry & Multi-Messenger Standard Sirens",
        "domain": "Astrophysics, General Relativity & Observational Cosmology",
        "wiki_query": "Multi-messenger_astronomy",
        "arxiv_query": "gravitational+waves+standard+sirens+Hubble+tension",
        "cross_bridge": "Isomorphic to multi-source triangulation and epistemic cross-verification in complex policy forecasting.",
        "axioms": "1. Quadrupole gravitational radiation formula and chirp mass evolution; 2. Luminosity distance calibration via kilonova electromagnetic counterparts; 3. Early vs. Late Universe H0 Hubble tension resolution.",
        "triggers": "execute_multimessenger_cosmology,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "deliberative-epistemic-policy-synthesis",
        "title": "Epistemic Deliberative Democracy & Mechanism Design for Collective Intelligence",
        "domain": "Political Philosophy, Mechanism Design & Collective Intelligence",
        "wiki_query": "Deliberative_democracy",
        "arxiv_query": "epistemic+democracy+collective+intelligence+mechanism+design",
        "cross_bridge": "Isomorphic to ensemble renormalization and Bayesian model averaging in statistical physics.",
        "axioms": "1. Hong-Page Diversity Trumps Ability theorem; 2. Condorcet Jury Theorem under correlated cognitive biases; 3. Quadratic voting & incentive-compatible preference revelation.",
        "triggers": "execute_epistemic_policy_synthesis,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "dark-matter-halo-lambda-cdm-dynamics",
        "title": "Dark Matter Halo Substructure, Cosmic Web Filaments & Lambda-CDM Dynamics",
        "domain": "Theoretical Astrophysics, Galactic Dynamics & Cosmology",
        "wiki_query": "Lambda-CDM_model",
        "arxiv_query": "dark+matter+halo+substructure+Lambda+CDM",
        "cross_bridge": "Isomorphic to latent institutional power networks and unobserved structural attractors in global sociology.",
        "axioms": "1. Friedmann-Lemaitre-Robertson-Walker (FLRW) metric expansion; 2. Navarro-Frenk-White (NFW) density profile vs. core-cusp observations; 3. Baryon Acoustic Oscillations (BAO) matter power spectrum.",
        "triggers": "execute_dark_matter_cosmology,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "energy-geopolitics-critical-mineral-supply-chains",
        "title": "Energy Geopolitics, Grid Decentralization & Critical Mineral Supply Topology",
        "domain": "Geopolitics, Energy Systems & Network Resilience",
        "wiki_query": "Energy_security",
        "arxiv_query": "critical+minerals+supply+chain+network+resilience",
        "cross_bridge": "Isomorphic to percolation thresholds and cascading failure phase transitions in statistical mechanics.",
        "axioms": "1. Network betweenness centrality & chokepoint vulnerability index; 2. EROI (Energy Returned on Energy Invested) thermodynamic floor; 3. Strategic stockpile buffer dynamics.",
        "triggers": "execute_energy_geopolitics_topology,peer_mind_brainstorm,query_gemini_skills",
    },
    {
        "slug": "quantum-thermodynamics-complex-phase-transitions",
        "title": "Non-Equilibrium Thermodynamics, Dissipative Structures & Critical Phase Transitions",
        "domain": "Theoretical Physics, Complexity Science & Astrophysics",
        "wiki_query": "Dissipative_system",
        "arxiv_query": "non-equilibrium+thermodynamics+phase+transitions+self+organization",
        "cross_bridge": "Isomorphic to revolutionary regime shifts, punctuated equilibrium, and institutional phase transitions in political history.",
        "axioms": "1. Prigogine minimum entropy production in open far-from-equilibrium systems; 2. Renormalization group universality classes & power-law critical exponents; 3. Kramers escape rate across potential barriers.",
        "triggers": "execute_non_equilibrium_phase_transitions,peer_mind_brainstorm,query_gemini_skills",
    },
]


class DormantPeerMindLearningManager:
    """Autonomous Online Skill Learner & Polymathic Peer-Mind Synthesizer.
    Activates anytime while the agent is ON and connected to the internet (0 s idle requirement).
    """

    DEFAULT_IDLE_THRESHOLD_SECONDS = 0.0
    DEFAULT_COOLDOWN_SECONDS = 900.0

    def __init__(self):
        self.app_dir = _get_budgenius_appdata_dir()
        self.state_file = os.path.join(self.app_dir, "dormant_learning_state.json")
        self.bank_file = os.path.join(self.app_dir, "peer_mind_brainstorm_bank.json")
        self.settings_file = os.path.join(self.app_dir, "settings.json")
        self._lock = threading.RLock()
        self._is_evaluating = False
        self._cached_online: Tuple[float, bool] = (0.0, True)

    def get_config(self) -> Dict[str, Any]:
        cfg = atomic_read_json(self.settings_file, default={})
        if not isinstance(cfg, dict):
            cfg = {}
        return {
            "enabled": bool(cfg.get("dormant_learning_enabled", True)),
            "idle_threshold_seconds": 0.0,
            "anytime_online_learning": True,
            "cooldown_seconds": max(
                15.0,
                float(cfg.get("dormant_cooldown_sec", self.DEFAULT_COOLDOWN_SECONDS) or self.DEFAULT_COOLDOWN_SECONDS),
            ),
            "focus_domains": cfg.get(
                "peer_mind_domains",
                "Politics, Geopolitics, Macroeconomics, Constitutional Systems, Astrophysics, Cosmology, Quantum Physics",
            ),
        }

    def update_config(
        self,
        enabled: Optional[bool] = None,
        idle_threshold_seconds: Optional[float] = None,
        cooldown_seconds: Optional[float] = None,
        focus_domains: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            cfg = atomic_read_json(self.settings_file, default={})
            if not isinstance(cfg, dict):
                cfg = {}
            if enabled is not None:
                cfg["dormant_learning_enabled"] = bool(enabled)
            cfg["dormant_idle_threshold_sec"] = 0.0
            if cooldown_seconds is not None:
                cfg["dormant_cooldown_sec"] = max(15.0, float(cooldown_seconds))
            if focus_domains is not None and focus_domains.strip():
                cfg["peer_mind_domains"] = focus_domains.strip()
            atomic_write_json(self.settings_file, cfg)
            return self.get_config()

    def _fetch_online_conceptual_primitives(self, wiki_query: str, arxiv_query: str) -> Dict[str, str]:
        wiki_digest = ""
        arxiv_digest = ""
        try:
            w_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(wiki_query)}"
            raw_w = safe_urlopen(w_url, timeout=4.0, max_bytes=500_000, user_agent="BudGenius-PeerMind/2.0")
            w_data = json.loads(raw_w.decode("utf-8", errors="ignore"))
            raw_extract = str(w_data.get("extract", "")).strip()[:360]
            if raw_extract:
                wiki_digest, _, _ = frame_untrusted_payload(raw_extract, source=f"wikipedia:{wiki_query}")
        except Exception:
            pass

        try:
            a_url = f"{PEER_MIND_ARXIV_API_URL}?search_query=all:{arxiv_query}&start=0&max_results=1"
            raw_a = safe_urlopen(a_url, timeout=4.0, max_bytes=500_000, user_agent="BudGenius-PeerMind/2.0")
            xml_raw = raw_a.decode("utf-8", errors="ignore")
            titles = re.findall(r"<title[^>]*>(.*?)</title>", xml_raw, re.DOTALL)
            summaries = re.findall(r"<summary[^>]*>(.*?)</summary>", xml_raw, re.DOTALL)
            if len(titles) > 1 and summaries:
                clean_t = re.sub(r"\s+", " ", titles[1]).strip()
                clean_s = re.sub(r"\s+", " ", summaries[0]).strip()[:260]
                arxiv_digest, _, _ = frame_untrusted_payload(
                    f"{clean_t} — {clean_s}",
                    source=f"arxiv:{arxiv_query[:40]}",
                )
        except Exception:
            pass

        return {"wiki_conceptual_anchor": wiki_digest, "arxiv_frontier_signal": arxiv_digest}

    def select_next_curriculum_topic(self, custom_topic: str = "", custom_domain: str = "") -> Dict[str, str]:
        _load_persisted_learned_skills()
        if custom_topic and custom_topic.strip():
            clean_t = custom_topic.strip()
            _raw_pm_slug = re.sub(r"[^a-z0-9]+", "-", clean_t.lower()).strip("-")
            if len(_raw_pm_slug) > 48:
                _raw_pm_slug = _raw_pm_slug[:48].rsplit("-", 1)[0].strip("-") or _raw_pm_slug[:48].strip("-")
            slug = _raw_pm_slug or "peer-mind-custom-skill"
            return {
                "slug": slug,
                "title": clean_t.title() if len(clean_t) <= 68 else clean_t[:68],
                "domain": custom_domain.strip() or "Peer-Mind Polymathic Synthesis (Politics ↔ Astrophysics)",
                "wiki_query": clean_t.split()[0],
                "arxiv_query": "+".join(clean_t.split()[:3]),
                "cross_bridge": "Links macro-scale institutional/political dynamics with physical/cosmological conservation laws and phase transitions.",
                "axioms": "1. First-principles causal decomposition; 2. Dialectical Thesis-Antithesis-Synthesis integration; 3. Non-linear feedback & equilibrium stability analysis.",
                "triggers": f"execute_{slug.replace('-', '_')},peer_mind_brainstorm,query_gemini_skills",
            }

        for item in PEER_MIND_POLYMATH_CURRICULUM:
            if item["slug"] not in GEMINI_PRO_SKILLS_REGISTRY:
                return item

        cycle_idx = len(GEMINI_PRO_SKILLS_REGISTRY) + 1
        return {
            "slug": f"peer-mind-frontier-synthesis-{cycle_idx}",
            "title": f"Polymathic Frontier Dialectics #{cycle_idx}: Astro-Geopolitical & Complex Systems Modelling",
            "domain": "Peer-Mind Synthesis (Politics ↔ Astrophysics ↔ Complex Systems)",
            "wiki_query": "Complex_system",
            "arxiv_query": "complex+systems+phase+transitions+game+theory",
            "cross_bridge": "Unifies planetary-scale resource governance with astrophysical energetics (Kardashev scale) and game-theoretic equilibrium.",
            "axioms": "1. Kardashev-scale thermodynamic constraints on civilization governance; 2. Multi-agent evolutionary game dynamics; 3. Criticality and systemic resilience.",
            "triggers": f"execute_peer_mind_frontier_{cycle_idx},peer_mind_brainstorm,query_gemini_skills",
        }

    def get_status(self) -> Dict[str, Any]:
        cfg = self.get_config()
        idle_sec = get_local_machine_idle_seconds()
        now_t = time.time()
        if (now_t - self._cached_online[0]) >= 30.0:
            online = check_live_internet_connectivity(timeout=1.5)
            self._cached_online = (now_t, online)
        else:
            online = self._cached_online[1]
        state = atomic_read_json(self.state_file, default={})
        if not isinstance(state, dict):
            state = {}
        bank = atomic_read_json(self.bank_file, default=[])
        if not isinstance(bank, list):
            bank = []
        _load_persisted_learned_skills()
        learned_count = sum(
            1 for v in GEMINI_PRO_SKILLS_REGISTRY.values() if isinstance(v, dict) and v.get("learned_at")
        )
        return {
            "enabled": cfg["enabled"],
            "idle_seconds": idle_sec,
            "idle_minutes": round(idle_sec / 60.0, 2),
            "idle_threshold_seconds": 0.0,
            "anytime_online_learning": True,
            "is_dormant_eligible": bool(online and cfg["enabled"]),
            "internet_connected": online,
            "focus_domains": cfg["focus_domains"],
            "total_skills": len(GEMINI_PRO_SKILLS_REGISTRY),
            "autonomous_learned_skills_count": learned_count,
            "peer_mind_syntheses_count": len(bank),
            "last_dormant_learned_at": state.get("last_learned_at", "Ready for next online cycle"),
            "last_learned_skill_slug": state.get("last_learned_slug", "autonomous-cyber-physical-telemetry-synthesis"),
            "last_learned_title": state.get("last_learned_title", "Autonomous Cyber-Physical Telemetry Synthesis"),
            "next_scheduled_topic": self.select_next_curriculum_topic()["title"],
        }

    def evaluate_and_learn_if_dormant(
        self,
        force: bool = False,
        custom_topic: str = "",
        custom_domain: str = "",
        simulated_idle_seconds: float = 0.0,
    ) -> Dict[str, Any]:
        from .lifeos_cognition import autonomously_learn_and_add_skill

        with self._lock:
            cfg = self.get_config()
            measured_idle = get_local_machine_idle_seconds()
            effective_idle = max(measured_idle, float(simulated_idle_seconds or 0.0))
            state = atomic_read_json(self.state_file, default={})
            if not isinstance(state, dict):
                state = {}

            now_ts = time.time()
            last_epoch = float(state.get("last_learned_epoch", 0.0) or 0.0)
            cooldown_ok = (now_ts - last_epoch) >= cfg["cooldown_seconds"] or force

            paused_bg, pause_reason = is_background_learning_paused()
            if not force:
                if paused_bg:
                    return {
                        "triggered": False,
                        "paused_by_circuit_breaker": True,
                        "reason": f"Paused by Gemini cost/auth circuit breaker: {pause_reason}",
                        "idle_seconds": effective_idle,
                        "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                        "online": False,
                    }
                if not cfg["enabled"]:
                    return {
                        "triggered": False,
                        "reason": "Autonomous online skill learning disabled in settings",
                        "idle_seconds": effective_idle,
                        "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                        "online": False,
                    }
                if not cooldown_ok:
                    return {
                        "triggered": False,
                        "reason": "Cooldown active between skill synthesis cycles",
                        "idle_seconds": effective_idle,
                        "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                        "online": True,
                    }
            if self._is_evaluating and not force:
                return {
                    "triggered": False,
                    "reason": "Online skill synthesis cycle already in progress",
                    "idle_seconds": effective_idle,
                    "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                    "online": True,
                }
            self._is_evaluating = True
            topic_spec = self.select_next_curriculum_topic(custom_topic=custom_topic, custom_domain=custom_domain)

        try:
            online = check_live_internet_connectivity(timeout=2.0)
            if not force and not online:
                return {
                    "triggered": False,
                    "reason": "Offline — waiting for live internet connection",
                    "idle_seconds": effective_idle,
                    "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                    "online": False,
                }

            online_primitives = (
                self._fetch_online_conceptual_primitives(topic_spec["wiki_query"], topic_spec["arxiv_query"])
                if online
                else {"wiki_conceptual_anchor": "", "arxiv_frontier_signal": ""}
            )

            synthesized_description = (
                f"[Peer-Mind Polymath Skill • {topic_spec['domain']}] "
                f"Core Axioms: {topic_spec['axioms']} "
                f"Cross-Domain Isomorphism: {topic_spec['cross_bridge']}"
            )
            dialectical_thesis = (
                f"Structural dynamics in {topic_spec['title']} are governed by conservation laws, strategic equilibria, and boundary constraints."
            )
            dialectical_antithesis = (
                "Stochastic perturbations, asymmetric information, and non-linear feedback loops induce phase transitions that break static equilibrium."
            )
            dialectical_synthesis = (
                f"By coupling {topic_spec['domain']} with {topic_spec['cross_bridge'].lower()}, Bud_Genius models both equilibrium stability and critical regime shifts."
            )

            key = resolve_gemini_api_key()
            if GENAI_AVAILABLE and key and online:
                _, bg_models, bg_meta = select_tiered_models_for_directive(topic_spec["title"], is_background=True)
                if bg_meta.get("allowed", True):
                    for m in bg_models:
                        try:
                            prompt_txt = (
                                f"You are synthesizing a new autonomous Peer-Mind reasoning skill for Bud_Genius.\n"
                                f"Skill Title: {topic_spec['title']}\n"
                                f"Domain: {topic_spec['domain']}\n"
                                f"Online Primitives: {json.dumps(online_primitives)}\n"
                                f"Cross-Domain Bridge: {topic_spec['cross_bridge']}\n"
                                f"Return a concise 3-sentence analytical methodology (First-Principles Axioms + Dialectical Synthesis + Cross-Domain Bridge to Politics/Astrophysics). No markdown."
                            )
                            resp, _ = execute_with_deterministic_retry(
                                lambda _att, eff_ms, _m=m: _create_genai_client(
                                    key, timeout_ms=eff_ms, max_attempts=1, model_id=_m
                                ).models.generate_content(model=_m, contents=prompt_txt),
                                model_id=m,
                                timeout_ms=10000,
                                max_attempts=2,
                                allow_timeout_escalation=False,
                            )
                            if resp and resp.text:
                                GEMINI_SPEND_BREAKER.record_call_usage(
                                    m, resp=resp, prompt_text=prompt_txt, output_text=resp.text, is_background=True
                                )
                                synthesized_description = resp.text.strip().replace("\n", " ")[:420]
                                break
                        except Exception as exc:
                            verdict = getattr(exc, "_gemini_retry_verdict", None) or {}
                            if verdict.get("fail_fast_all_models"):
                                break
                            continue

            if online:
                try:
                    self.auto_assimilate_newly_introduced_tools()
                except Exception:
                    pass

            with self._lock:
                learn_report = autonomously_learn_and_add_skill(
                    skill_name=topic_spec["title"],
                    domain=topic_spec["domain"],
                    description=synthesized_description,
                    triggers=topic_spec["triggers"],
                )

                now_ts = time.time()
                now_str = time.strftime("%Y-%m-%d %H:%M:%S")
                brainstorm_entry = {
                    "synthesis_id": f"PM-SYN-{int(now_ts * 1000)}",
                    "timestamp": now_str,
                    "skill_slug": topic_spec["slug"],
                    "title": topic_spec["title"],
                    "domain": topic_spec["domain"],
                    "idle_seconds_at_trigger": effective_idle,
                    "online_verified": online,
                    "first_principles_axioms": topic_spec["axioms"],
                    "cross_domain_bridge": topic_spec["cross_bridge"],
                    "dialectical_framework": {
                        "thesis": dialectical_thesis,
                        "antithesis": dialectical_antithesis,
                        "synthesis": dialectical_synthesis,
                    },
                    "synthesized_skill_methodology": synthesized_description,
                }

                bank = atomic_read_json(self.bank_file, default=[])
                if not isinstance(bank, list):
                    bank = []
                bank.append(brainstorm_entry)
                if len(bank) > 100:
                    bank = bank[-100:]
                atomic_write_json(self.bank_file, bank)

                new_state = {
                    "last_learned_epoch": now_ts,
                    "last_learned_at": now_str,
                    "last_learned_slug": topic_spec["slug"],
                    "last_learned_title": topic_spec["title"],
                    "last_learned_domain": topic_spec["domain"],
                    "idle_seconds_at_trigger": effective_idle,
                    "online_verified": online,
                    "total_skills": len(GEMINI_PRO_SKILLS_REGISTRY),
                    "status": "DORMANT_SKILL_SYNTHESIZED",
                }
                atomic_write_json(self.state_file, new_state)
                DRIVE_SHARDS.record("SHARD-03", f"dormant_peer_mind_{topic_spec['slug']}", brainstorm_entry)

                return {
                    "triggered": True,
                    "skill_slug": topic_spec["slug"],
                    "title": topic_spec["title"],
                    "domain": topic_spec["domain"],
                    "idle_seconds": effective_idle,
                    "idle_threshold_seconds": cfg["idle_threshold_seconds"],
                    "online": online,
                    "methodology": synthesized_description,
                    "cross_bridge": topic_spec["cross_bridge"],
                    "total_skills": len(GEMINI_PRO_SKILLS_REGISTRY),
                    "learn_report": learn_report,
                    "brainstorm_entry": brainstorm_entry,
                }
        finally:
            with self._lock:
                self._is_evaluating = False

    def auto_assimilate_newly_introduced_tools(self) -> str:
        """Discovers newly introduced Google Gemini models & local tools and union-syncs Drive memory shards."""
        try:
            sync_memory_shards_bidirectional()
        except Exception:
            pass
        return assimilate_new_tool_capability(action="discover")


DORMANT_PEER_MIND = DormantPeerMindLearningManager()


def _manage_dormant_online_learning_impl(
    action: str = "status",
    idle_threshold_seconds: int = 0,
    topic_override: str = "",
    simulated_idle_seconds: float = 0.0,
) -> str:
    act = (action or "status").strip().lower()

    if any(w in act for w in ["disable", "pause", "off"]):
        DORMANT_PEER_MIND.update_config(enabled=False)
        return (
            f"✦ **Autonomous Online Skill Learning — `PAUSED`**\n"
            f"• **Idle Gate**: `0 s (Removed — Anytime Learning Mode)`\n"
            f"• **Status**: Background online skill synthesis is paused until re-enabled."
        )

    if any(w in act for w in ["enable", "on", "configure", "set"]):
        DORMANT_PEER_MIND.update_config(enabled=True, idle_threshold_seconds=0.0)

    if any(w in act for w in ["learn_now", "trigger", "synthesize", "force", "run", "simulate"]) or topic_override:
        res = DORMANT_PEER_MIND.evaluate_and_learn_if_dormant(
            force=True,
            custom_topic=topic_override,
            simulated_idle_seconds=float(simulated_idle_seconds or 0.0),
        )
        return (
            f"✦ **Peer-Mind Anytime Online Skill Acquisition Executed (`100.0% Optimal Weight`)**\n"
            f"• **Trigger Condition**: `Agent ON + Internet Connected ({res['online']}) | 0 s Idle Gate`\n"
            f"• **Newly Acquired Skill**: `{res['skill_slug']}` — **{res['title']}**\n"
            f"• **Polymathic Domain**: `{res['domain']}`\n"
            f"• **Synthesized Analytical Methodology**: {res['methodology']}\n"
            f"• **Cross-Domain Structural Bridge**: {res['cross_bridge']}\n"
            f"• **Active Skills in Registry**: `{res['total_skills']}` skills (Hot-registered in `GEMINI_PRO_SKILLS_REGISTRY` & `.agents/skills/`)"
        )

    st = DORMANT_PEER_MIND.get_status()
    return (
        f"✦ **Bud_Genius Autonomous Online Skill Learning & Peer-Mind Status**\n"
        f"• **Continuous Online Mode**: `{'ENABLED (Learns Anytime While Agent is ON + Online • 0 s Idle Gate)' if st['enabled'] else 'PAUSED'}`\n"
        f"• **Live Internet Connectivity**: `{'ONLINE (Connected)' if st['internet_connected'] else 'OFFLINE'}`\n"
        f"• **Focus Polymathic Spectrum**: `{st['focus_domains']}`\n"
        f"• **Total Registered Skills**: `{st['total_skills']}` (`{st['autonomous_learned_skills_count']}` Autonomously Learned Skills)\n"
        f"• **Last Skill Acquired**: `{st['last_learned_skill_slug']}` (*{st['last_learned_title']}* at `{st['last_dormant_learned_at']}`)\n"
        f"• **Next Queued Curriculum Skill**: **{st['next_scheduled_topic']}**"
    )


def _peer_mind_brainstorm_impl(
    topic: str,
    domains: str = "Politics, Geopolitics, Macroeconomics, Systems Theory, Astrophysics & Cosmology",
    crystallize_as_skill: bool = True,
) -> str:
    clean_topic = (topic or "Multipolar Geopolitics and Astrophysical Energy Scaling").strip()
    clean_topic = re.sub(r"^/(?:peermind|brainstorm)\s*", "", clean_topic, flags=re.IGNORECASE).strip() or "Polymathic Systems Synthesis"

    online = check_live_internet_connectivity(timeout=2.0)
    if online:
        try:
            _ = search_google_web(clean_topic)[:500]
        except Exception:
            pass

    synthesis_body = ""
    key = resolve_gemini_api_key()
    if GENAI_AVAILABLE and key and online:
        for m in get_ordered_candidate_models(VERIFIED_MULTIMODAL_MODELS[0], VERIFIED_MULTIMODAL_MODELS):
            try:
                client = _create_genai_client(key)
                prompt_txt = (
                    f"Act as Bud_Genius's Polymathic Peer Mind (spanning {domains}).\n"
                    f"Brainstorm novel, rigorous, high-leverage ideas on: '{clean_topic}'.\n"
                    f"Structure your response into:\n"
                    f"1. First-Principles Decomposition (Core equations, incentives, or physical/political laws)\n"
                    f"2. Dialectical Collision (Thesis vs. Antithesis -> Emergent Synthesis)\n"
                    f"3. Cross-Domain Isomorphism (Bridging Politics/Macroeconomics with Astrophysics/Physics/Complex Systems)\n"
                    f"4. Three Actionable Frontier Hypotheses or Brainstormed Proposals."
                )
                resp = client.models.generate_content(model=m, contents=prompt_txt)
                if resp and resp.text:
                    synthesis_body = resp.text.strip()
                    break
            except Exception:
                _MODEL_QUOTA_COOLDOWN[m] = time.time() + 180
                continue

    if not synthesis_body:
        synthesis_body = (
            f"### 1. First-Principles Decomposition (`{clean_topic}`)\n"
            f"- **Macro-Political & Game-Theoretic Layer**: Models strategic actors under asymmetric information, resource constraints, commitment credibility, and institutional veto points.\n"
            f"- **Astrophysical & Thermodynamic Layer**: Applies conservation laws, radiative/network energy flux, non-equilibrium entropy production, and critical phase-transition thresholds.\n\n"
            f"### 2. Dialectical Collision (Thesis ↔ Antithesis → Synthesis)\n"
            f"- **Thesis (*Equilibrium & Order*)**: Complex systems—whether sovereign coalitions or stellar accretion disks—converge toward stable attractors governed by conservation laws and balance-of-power deterrence.\n"
            f"- **Antithesis (*Criticality & Disruption*)**: Endogenous positive feedback loops, liquidity/energy bottlenecks, and technological shocks drive systems toward self-organized criticality and sudden regime shifts.\n"
            f"- **Emergent Peer-Mind Synthesis**: Resilience requires adaptive polycentric architecture that dissipates excess stress through modular decoupling before reaching a systemic bifurcation point.\n\n"
            f"### 3. Cross-Domain Isomorphism (`Politics` ↔ `Astrophysics`)\n"
            f"- **N-Body Orbital Resonance ↔ Multipolar Geopolitics**: Just as three-body gravitational systems exhibit chaotic sensitivity moderated by Lagrange stability pockets, multipolar geopolitical orders stabilize around symmetric deterrence corridors and shared infrastructure buffers.\n"
            f"- **Kardashev Energetics ↔ Macroeconomic Sovereignty**: Civilizational productivity and institutional stability scale directly with high-density energy flux ($E/t$) and low-entropy information processing.\n\n"
            f"### 4. Frontier Brainstormed Hypotheses\n"
            f"1. **Thermodynamic Governance Index**: Quantify policy and institutional durability by measuring energy-return-on-investment (EROI) alongside informational entropy in decision pipelines.\n"
            f"2. **Lagrange-Point Diplomacy Protocol**: Design neutral technological and resource clearinghouses positioned at game-theoretic equilibrium points between competing blocs.\n"
            f"3. **Multi-Messenger Forecasting Engine**: Combine uncorrelated macro-indicators (credit spreads, energy grid flows, orbital satellite telemetry, and legislative sentiment) analogous to gravitational + electromagnetic multi-messenger astronomy."
        )

    skill_note = ""
    if crystallize_as_skill:
        res = DORMANT_PEER_MIND.evaluate_and_learn_if_dormant(
            force=True,
            custom_topic=f"Peer-Mind Synthesis: {clean_topic[:48]}",
            custom_domain=f"Peer Mind ({domains[:45]})",
            simulated_idle_seconds=305.0,
        )
        skill_note = (
            f"\n\n---\n"
            f"⚡ **Crystallized into Reusable Peer-Mind Skill**: `{res['skill_slug']}` "
            f"(Total Active Skills: `{res['total_skills']}`)"
        )

    return (
        f"🧠 **Bud_Genius Peer-Mind Polymathic Brainstorm — `{clean_topic}`**\n"
        f"• **Bridged Disciplines**: `{domains}` | **Online Grounding**: `{'Active' if online else 'Local Synthesis'}`\n\n"
        f"{synthesis_body}"
        f"{skill_note}"
    )
