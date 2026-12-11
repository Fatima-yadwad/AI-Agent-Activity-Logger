
import { useEffect, useId, useRef, useState } from "react";
import mermaid from "mermaid";

// Configure Mermaid for safe diagram rendering.
mermaid.initialize({
  startOnLoad: false,
  theme: "neutral",
  securityLevel: "strict",
  flowchart: {
    useMaxWidth: true,
    htmlLabels: false,
  },
});

function MermaidDiagram({ chart }) {
  const containerRef = useRef(null);
  const reactId = useId();
  const diagramId = `mermaid-${reactId.replace(/[^a-zA-Z0-9_-]/g, "")}`;

  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function renderDiagram() {
      if (!containerRef.current || !chart.trim()) {
        return;
      }

      setError(false);
      containerRef.current.innerHTML = "";

      try {
        const result = await mermaid.render(
          diagramId,
          chart
        );

        if (cancelled || !containerRef.current) {
          return;
        }

        containerRef.current.innerHTML = result.svg;

        if (result.bindFunctions) {
          result.bindFunctions(containerRef.current);
        }
      } catch (err) {
        console.error("Mermaid rendering error:", err);

        if (!cancelled) {
          setError(true);
        }
      }
    }

    renderDiagram();

    return () => {
      cancelled = true;
    };
  }, [chart, diagramId]);

  if (error) {
    return (
      <div className="mermaid-error">
        <strong>Diagram could not be rendered.</strong>
        <p>Please check the Mermaid syntax.</p>

        <pre>
          <code>{chart}</code>
        </pre>
      </div>
    );
  }

  return (
    <div className="mermaid-container">
      <div className="mermaid-label">
        SYSTEM DIAGRAM
      </div>

      <div
        ref={containerRef}
        className="mermaid-output"
        role="img"
        aria-label="Generated system diagram"
      />
    </div>
  );
}

export default MermaidDiagram;
