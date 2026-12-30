/* FeedbackFlow — Rendu interactif des 10 graphiques Plotly du Dashboard RH */

(function () {
  "use strict";

  let currentPayload = window.__DASHBOARD_PAYLOAD__ || null;

  function isDark() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function baseLayout(extra = {}) {
    const dark = isDark();
    return Object.assign(
      {
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: {
          family: "Plus Jakarta Sans, Inter, sans-serif",
          color: dark ? "#CBD5E1" : "#334155",
          size: 12,
        },
        margin: { t: 18, r: 20, b: 44, l: 48 },
        xaxis: {
          gridcolor: dark ? "rgba(148,163,184,0.12)" : "rgba(15,23,42,0.06)",
          zerolinecolor: dark ? "rgba(148,163,184,0.2)" : "rgba(15,23,42,0.1)",
        },
        yaxis: {
          gridcolor: dark ? "rgba(148,163,184,0.12)" : "rgba(15,23,42,0.06)",
          zerolinecolor: dark ? "rgba(148,163,184,0.2)" : "rgba(15,23,42,0.1)",
        },
        hoverlabel: {
          bgcolor: dark ? "#0F172A" : "#FFFFFF",
          bordercolor: "#4F46E5",
          font: { color: dark ? "#F8FAFC" : "#0F172A", size: 12 },
        },
      },
      extra
    );
  }

  const PLOT_CONFIG = {
    responsive: true,
    displayModeBar: false,
  };

  function emptyPlot(elId, message = "Aucune donnée pour ces filtres") {
    Plotly.newPlot(
      elId,
      [],
      baseLayout({
        xaxis: { visible: false },
        yaxis: { visible: false },
        annotations: [
          {
            text: message,
            showarrow: false,
            font: { size: 13, color: isDark() ? "#94A3B8" : "#64748B" },
          },
        ],
      }),
      PLOT_CONFIG
    );
  }

  function renderAllCharts(payload) {
    if (!payload || !payload.charts || !window.Plotly) return;
    currentPayload = payload;
    const c = payload.charts;

    // 1. Suggestions par thème (Histogramme)
    if (c.themes.labels.length) {
      Plotly.newPlot(
        "chartThemes",
        [
          {
            type: "bar",
            x: c.themes.labels,
            y: c.themes.values,
            marker: { color: c.themes.colors, line: { width: 0 } },
            hovertemplate: "<b>%{x}</b><br>%{y} suggestion(s)<extra></extra>",
          },
        ],
        baseLayout({
          margin: { t: 16, r: 16, b: 86, l: 42 },
          xaxis: { tickangle: -28, gridcolor: "rgba(0,0,0,0)" },
          bargap: 0.28,
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartThemes");

    // 2. Sentiments (Anneau)
    if (c.sentiments.values.some((v) => v > 0)) {
      Plotly.newPlot(
        "chartSentiments",
        [
          {
            type: "pie",
            hole: 0.56,
            labels: c.sentiments.labels,
            values: c.sentiments.values,
            marker: { colors: c.sentiments.colors, line: { color: isDark() ? "#131C31" : "#FFFFFF", width: 2 } },
            textinfo: "percent",
            hovertemplate: "<b>%{label}</b><br>%{value} suggestion(s) (%{percent})<extra></extra>",
          },
        ],
        baseLayout({
          margin: { t: 12, r: 12, b: 36, l: 12 },
          showlegend: true,
          legend: { orientation: "h", y: -0.1, x: 0.5, xanchor: "center" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartSentiments");

    // 3. Statuts (Circulaire)
    if (c.statuts.values.some((v) => v > 0)) {
      Plotly.newPlot(
        "chartStatuts",
        [
          {
            type: "pie",
            labels: c.statuts.labels,
            values: c.statuts.values,
            marker: { colors: c.statuts.colors, line: { color: isDark() ? "#131C31" : "#FFFFFF", width: 2 } },
            textinfo: "percent",
            hovertemplate: "<b>%{label}</b><br>%{value} suggestion(s) (%{percent})<extra></extra>",
          },
        ],
        baseLayout({
          margin: { t: 12, r: 12, b: 36, l: 12 },
          showlegend: true,
          legend: { orientation: "h", y: -0.1, x: 0.5, xanchor: "center" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartStatuts");

    // 4. Évolution mensuelle (Courbe)
    if (c.evolution.labels.length) {
      Plotly.newPlot(
        "chartEvolution",
        [
          {
            type: "scatter",
            mode: "lines+markers",
            x: c.evolution.labels,
            y: c.evolution.values,
            fill: "tozeroy",
            fillcolor: "rgba(79, 70, 229, 0.14)",
            line: { color: "#4F46E5", width: 3, shape: "spline" },
            marker: { size: 7, color: "#4F46E5" },
            hovertemplate: "<b>%{x}</b><br>%{y} suggestion(s)<extra></extra>",
          },
        ],
        baseLayout({ margin: { t: 16, r: 20, b: 48, l: 42 } }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartEvolution");

    // 5. Top 10 des priorités (Barres horizontales)
    if (c.top10.labels.length) {
      Plotly.newPlot(
        "chartTop10",
        [
          {
            type: "bar",
            orientation: "h",
            y: c.top10.labels,
            x: c.top10.values,
            marker: { color: c.top10.colors },
            customdata: c.top10.votes,
            hovertemplate: "<b>%{y}</b><br>Score : %{x:.1f}/100<br>Votes : %{customdata}<extra></extra>",
          },
        ],
        baseLayout({
          margin: { t: 12, r: 24, b: 38, l: 215 },
          xaxis: { range: [0, 105], title: "Score / 100" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartTop10");

    // 6. Délais moyens par thème
    if (c.delais.labels.length) {
      Plotly.newPlot(
        "chartDelais",
        [
          {
            type: "bar",
            name: "D1 (Reçu→Étudié)",
            x: c.delais.labels,
            y: c.delais.d1,
            marker: { color: "#3B82F6" },
          },
          {
            type: "bar",
            name: "D2 (Étudié→Retenu)",
            x: c.delais.labels,
            y: c.delais.d2,
            marker: { color: "#F59E0B" },
          },
          {
            type: "bar",
            name: "D3 (Retenu→Réalisé)",
            x: c.delais.labels,
            y: c.delais.d3,
            marker: { color: "#10B981" },
          },
        ],
        baseLayout({
          barmode: "stack",
          margin: { t: 16, r: 16, b: 86, l: 48 },
          xaxis: { tickangle: -28 },
          yaxis: { title: "Jours (moyenne)" },
          legend: { orientation: "h", y: 1.12, x: 0.5, xanchor: "center" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartDelais", "Aucune suggestion réalisée sur cette sélection");

    // 7. Sentiments par thème (barres empilées)
    if (c.sent_theme.labels.length) {
      Plotly.newPlot(
        "chartSentTheme",
        [
          { type: "bar", name: "Positif", x: c.sent_theme.labels, y: c.sent_theme.positif, marker: { color: "#10B981" } },
          { type: "bar", name: "Neutre", x: c.sent_theme.labels, y: c.sent_theme.neutre, marker: { color: "#3B82F6" } },
          { type: "bar", name: "Négatif", x: c.sent_theme.labels, y: c.sent_theme.negatif, marker: { color: "#EF4444" } },
        ],
        baseLayout({
          barmode: "stack",
          margin: { t: 16, r: 16, b: 86, l: 42 },
          xaxis: { tickangle: -28 },
          legend: { orientation: "h", y: 1.12, x: 0.5, xanchor: "center" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartSentTheme");

    // 8. Mots-clés les plus fréquents
    if (c.keywords.labels.length) {
      Plotly.newPlot(
        "chartKeywords",
        [
          {
            type: "bar",
            orientation: "h",
            y: c.keywords.labels,
            x: c.keywords.values,
            marker: { color: "#6366F1" },
            hovertemplate: "<b>%{y}</b> : %{x} occurrences<extra></extra>",
          },
        ],
        baseLayout({ margin: { t: 12, r: 22, b: 36, l: 110 } }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartKeywords");

    // 9. Activité des votes
    if (c.votes.labels.length) {
      Plotly.newPlot(
        "chartVotes",
        [
          {
            type: "scatter",
            mode: "lines+markers",
            x: c.votes.labels,
            y: c.votes.values,
            fill: "tozeroy",
            fillcolor: "rgba(16, 185, 129, 0.14)",
            line: { color: "#10B981", width: 3, shape: "spline" },
            marker: { size: 7, color: "#10B981" },
            hovertemplate: "<b>%{x}</b><br>%{y} vote(s)<extra></extra>",
          },
        ],
        baseLayout({ margin: { t: 16, r: 20, b: 48, l: 42 } }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartVotes");

    // 10. Répartition des priorités (Anneau)
    if (c.priorites.values.some((v) => v > 0)) {
      Plotly.newPlot(
        "chartPriorites",
        [
          {
            type: "pie",
            hole: 0.56,
            labels: c.priorites.labels,
            values: c.priorites.values,
            marker: { colors: c.priorites.colors, line: { color: isDark() ? "#131C31" : "#FFFFFF", width: 2 } },
            textinfo: "percent",
            hovertemplate: "<b>%{label}</b><br>%{value} suggestion(s) (%{percent})<extra></extra>",
          },
        ],
        baseLayout({
          margin: { t: 12, r: 12, b: 36, l: 12 },
          showlegend: true,
          legend: { orientation: "h", y: -0.1, x: 0.5, xanchor: "center" },
        }),
        PLOT_CONFIG
      );
    } else emptyPlot("chartPriorites");
  }

  function updateKPIs(k) {
    const map = {
      kpiTotal: k.total_suggestions,
      kpiVotes: k.total_votes,
      kpiParticipants: k.employes_participants,
      kpiRealisation: `${k.taux_realisation} %`,
      kpiDelai: k.delai_moyen !== null && k.delai_moyen !== undefined ? `${k.delai_moyen} j` : "—",
      kpiPositif: `${k.pct_positif} %`,
      kpiNegatif: `${k.pct_negatif} %`,
      kpiGroupes: k.nb_groupes,
      kpiCritiques: k.nb_critiques,
      kpiRecu: k.recu,
      kpiEtudie: k.etudie,
      kpiRetenu: k.retenu,
      kpiRealise: k.realise,
    };
    Object.entries(map).forEach(([id, val]) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    });
  }

  function updateRecommendations(recs) {
    const box = document.getElementById("recommendationsContainer");
    if (!box || !Array.isArray(recs)) return;
    box.innerHTML = recs
      .map(
        (r) => `
      <div class="col-md-6 col-xl-4">
        <div class="ff-card h-100 p-3 border-start border-4 border-${r.niveau}">
          <div class="d-flex align-items-start gap-2">
            <i class="bi ${r.icone} text-${r.niveau} fs-5 mt-1"></i>
            <div>
              <div class="fw-bold small mb-1">${r.titre}</div>
              <div class="text-muted small">${r.texte}</div>
            </div>
          </div>
        </div>
      </div>`
      )
      .join("");
  }

  function updateExportLinks(paramsStr) {
    document.querySelectorAll(".js-export-link").forEach((a) => {
      const base = a.dataset.baseUrl;
      if (base) a.href = paramsStr ? `${base}?${paramsStr}` : base;
    });
  }

  async function applyDashboardFilters() {
    const form = document.getElementById("dashboardFiltersForm");
    if (!form) return;
    const params = new URLSearchParams(new FormData(form));
    const loader = document.getElementById("dashboardLoader");
    if (loader) loader.classList.remove("d-none");

    try {
      const resp = await fetch(`/api/dashboard/data?${params.toString()}`, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      const data = await resp.json();
      if (data.ok) {
        updateKPIs(data.kpis);
        renderAllCharts(data);
        updateRecommendations(data.recommendations);
        updateExportLinks(params.toString());
        window.history.replaceState({}, "", `${window.location.pathname}?${params.toString()}`);
      }
    } catch (err) {
      if (window.showToast) window.showToast("Erreur lors de l'actualisation du tableau de bord.", "danger");
    } finally {
      if (loader) loader.classList.add("d-none");
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (currentPayload) renderAllCharts(currentPayload);

    const form = document.getElementById("dashboardFiltersForm");
    if (form) {
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        applyDashboardFilters();
      });
      form.querySelectorAll("select, input[type='date']").forEach((el) => {
        el.addEventListener("change", applyDashboardFilters);
      });
    }

    const resetBtn = document.getElementById("resetFiltersBtn");
    if (resetBtn && form) {
      resetBtn.addEventListener("click", function () {
        form.reset();
        form.querySelectorAll("select").forEach((s) => (s.value = "all"));
        form.querySelectorAll("input[type='date']").forEach((i) => (i.value = ""));
        applyDashboardFilters();
      });
    }
  });

  window.addEventListener("ff:themechange", function () {
    if (currentPayload) renderAllCharts(currentPayload);
  });
})();
