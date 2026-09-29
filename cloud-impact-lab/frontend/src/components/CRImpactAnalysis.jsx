import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape from "cytoscape";
import dagre from "cytoscape-dagre";

cytoscape.use(dagre);

const GRAPH_STYLE = [
  {
    selector: "node",
    style: {
      "background-color": "#FFFFFF",
      "border-color": "#0B192C",
      "border-width": 1.5,
      color: "#0B192C",
      label: "data(label)",
      "font-size": 11,
      "font-weight": 600,
      "text-valign": "center",
      "text-halign": "center",
      "text-wrap": "ellipsis",
      "text-max-width": 105,
      width: 132,
      height: 48,
      shape: "round-rectangle",
    },
  },
  {
    selector: "edge",
    style: {
      width: 1.5,
      "line-color": "#AAB2BD",
      "target-arrow-color": "#AAB2BD",
      "target-arrow-shape": "triangle",
      "curve-style": "bezier",
      label: "data(label)",
      "font-size": 9,
      color: "#5D6878",
      "text-background-color": "#F8F9FA",
      "text-background-opacity": 0.9,
      "text-background-padding": 2,
    },
  },
  {
    selector: ".dimmed",
    style: {
      opacity: 0.2,
      "background-color": "#D3D3D3",
      "line-color": "#D3D3D3",
      "target-arrow-color": "#D3D3D3",
    },
  },
  {
    selector: "node.impact-path",
    style: {
      "background-color": "#EE0033",
      "border-color": "#A50024",
      "border-width": 4,
      color: "#FFFFFF",
      opacity: 1,
    },
  },
  {
    selector: "edge.impact-path",
    style: {
      width: 3,
      "line-color": "#EE0033",
      "target-arrow-color": "#EE0033",
      "target-arrow-shape": "triangle",
      "arrow-scale": 1.25,
      color: "#A50024",
      opacity: 1,
      "z-index": 10,
    },
  },
];

function ImpactGraph({ elements }) {
  const containerRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current) return undefined;

    const cy = cytoscape({
      container: containerRef.current,
      elements,
      style: GRAPH_STYLE,
      minZoom: 0.2,
      maxZoom: 2.5,
      wheelSensitivity: 0.2,
    });
    const layout = cy.layout({
      name: "dagre",
      rankDir: "TB",
      nodeSep: 42,
      rankSep: 80,
      edgeSep: 20,
      padding: 48,
      animate: false,
    });
    layout.one("layoutstop", () => {
      const path = cy.elements(".impact-path");
      cy.fit(path.length ? path : cy.elements(), 64);
    });
    layout.run();

    const observer = new ResizeObserver(() => {
      cy.resize();
      const path = cy.elements(".impact-path");
      cy.fit(path.length ? path : cy.elements(), 64);
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      cy.destroy();
    };
  }, [elements]);

  return <div ref={containerRef} className="h-full min-h-[520px] w-full" />;
}

function CheckItem({ ok, children }) {
  return (
    <li className="flex items-start gap-3 text-sm text-slate-700">
      <span
        className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-xs font-bold text-white ${
          ok ? "bg-emerald-500" : "bg-[#EE0033]"
        }`}
      >
        {ok ? "✓" : "!"}
      </span>
      <span>{children}</span>
    </li>
  );
}

export default function CRImpactAnalysis({
  apiBaseUrl = "",
  onApprove,
  onReject,
}) {
  const [changeRequests, setChangeRequests] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [graph, setGraph] = useState({ nodes: [], edges: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${apiBaseUrl}/api/cr`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Không tải được danh sách CR");
        return response.json();
      })
      .then((items) => {
        setChangeRequests(items);
        setSelectedId((current) => current || items[0]?.id || "");
      })
      .catch((reason) => {
        if (reason.name !== "AbortError") setError(reason.message);
      });
    return () => controller.abort();
  }, [apiBaseUrl]);

  useEffect(() => {
    if (!selectedId) {
      setLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setLoading(true);
    setError("");
    fetch(
      `${apiBaseUrl}/api/v1/cr/${encodeURIComponent(selectedId)}/blast-radius?include_context=true`,
      { signal: controller.signal },
    )
      .then((response) => {
        if (!response.ok) throw new Error("Không tải được blast radius của CR");
        return response.json();
      })
      .then(setGraph)
      .catch((reason) => {
        if (reason.name !== "AbortError") setError(reason.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [apiBaseUrl, selectedId]);

  const selectedCR = useMemo(() => {
    const fromList = changeRequests.find((item) => item.id === selectedId);
    const root = graph.nodes.find((item) => item.data.id === selectedId)?.data;
    return fromList || root || {};
  }, [changeRequests, graph.nodes, selectedId]);
  const elements = useMemo(
    () => [...graph.nodes, ...graph.edges],
    [graph],
  );
  const riskCode = selectedCR.risk_level === "HIGH" ? "R1" : "R2";
  const hasIsolation = /cô lập|co lap|drain|failover|chuyển.*tải|chuyen.*tai/i.test(
    selectedCR.reason || "",
  );
  const hasRollback = Boolean(selectedCR.rollback_plan?.trim());
  const impactCount = graph.nodes.filter(
    (node) => node.classes === "impact-path" && node.data.id !== selectedId,
  ).length;

  return (
    <main className="min-h-screen bg-[#F8F9FA] text-[#0B192C]">
      <header className="flex h-16 items-center justify-between bg-[#0B192C] px-6 text-white shadow-sm">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.22em] text-slate-300">
            AutoCAB
          </p>
          <h1 className="text-lg font-bold">CR Impact Analysis</h1>
        </div>
        <span className="rounded-full bg-white/10 px-3 py-1 text-xs">
          Neo4j topology
        </span>
      </header>

      <div className="flex min-h-[calc(100vh-4rem)] flex-col lg:flex-row">
        <aside className="w-full border-r border-slate-200 bg-white p-6 lg:w-[30%]">
          <label className="mb-2 block text-xs font-bold uppercase tracking-wider text-slate-500">
            Change Request
          </label>
          <select
            value={selectedId}
            onChange={(event) => setSelectedId(event.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 font-semibold outline-none focus:border-[#EE0033] focus:ring-2 focus:ring-red-100"
          >
            {changeRequests.map((cr) => (
              <option key={cr.id} value={cr.id}>
                {cr.id} · {cr.target_id}
              </option>
            ))}
          </select>

          <section className="mt-6 rounded-xl border border-slate-200 p-5 shadow-sm">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-xs uppercase tracking-wider text-slate-500">Mã CR</p>
                <h2 className="mt-1 text-xl font-extrabold">{selectedId || "—"}</h2>
              </div>
              <span className="rounded-md bg-[#EE0033] px-3 py-1.5 text-sm font-extrabold text-white">
                {riskCode}
              </span>
            </div>
            <dl className="mt-5 grid gap-3 text-sm">
              <div>
                <dt className="text-slate-500">Đối tượng</dt>
                <dd className="font-semibold">{selectedCR.target_id || "—"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Đội phụ trách</dt>
                <dd className="font-semibold">{selectedCR.owner_team || "—"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Trạng thái</dt>
                <dd className="font-semibold">{selectedCR.approval_status || "PENDING"}</dd>
              </div>
            </dl>
          </section>

          <section className="mt-5 rounded-xl bg-slate-50 p-5">
            <h3 className="font-bold">Checklist cảnh báo</h3>
            <ul className="mt-4 space-y-3">
              <CheckItem ok={hasIsolation}>Có phương án cô lập/chuyển tải</CheckItem>
              <CheckItem ok={hasRollback}>Có kịch bản rollback</CheckItem>
              <CheckItem ok={impactCount > 0}>
                Đã xác định chuỗi tác động ({impactCount} thành phần)
              </CheckItem>
            </ul>
          </section>

          <div className="mt-6 grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => onReject?.(selectedCR)}
              className="rounded-lg border-2 border-[#EE0033] px-4 py-2.5 font-bold text-[#EE0033] transition hover:bg-red-50"
            >
              Reject
            </button>
            <button
              type="button"
              onClick={() => onApprove?.(selectedCR)}
              className="rounded-lg bg-[#EE0033] px-4 py-2.5 font-bold text-white transition hover:bg-[#cf002d]"
            >
              Approve
            </button>
          </div>
        </aside>

        <section className="relative w-full bg-[#F8F9FA] lg:w-[70%]">
          {loading && (
            <div className="absolute inset-0 z-10 grid place-items-center bg-white/70 font-semibold">
              Đang truy vấn đồ thị tác động…
            </div>
          )}
          {error ? (
            <div className="m-8 rounded-lg border border-red-200 bg-red-50 p-4 text-sm font-semibold text-[#EE0033]">
              {error}
            </div>
          ) : (
            <ImpactGraph elements={elements} />
          )}
          <div className="pointer-events-none absolute bottom-5 right-5 flex gap-4 rounded-lg border border-slate-200 bg-white/95 px-4 py-2 text-xs shadow-sm">
            <span className="flex items-center gap-2">
              <i className="h-3 w-3 rounded-full bg-[#EE0033]" /> Chuỗi tác động
            </span>
            <span className="flex items-center gap-2">
              <i className="h-3 w-3 rounded-full bg-[#D3D3D3] opacity-50" /> Ngữ cảnh
            </span>
          </div>
        </section>
      </div>
    </main>
  );
}
