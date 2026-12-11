
import { useState } from "react";
import api, { getExecutionLogs } from "../services/api";
import MarkdownRenderer from "../components/MarkdownRenderer";

const modes = [
  {
    id: "conversation",
    name: "Conversation",
    icon: "◉",
    description: "A conversational agent workflow",
  },
  {
    id: "round_robin",
    name: "Round Robin",
    icon: "⟳",
    description: "Agents take turns processing tasks",
  },
  {
    id: "selector",
    name: "Selector",
    icon: "⌘",
    description: "Selects the most suitable agent",
  },
];

function getEventDescription(event) {
  const details = event.details || {};

  if (typeof details === "string") return details;

  if (event.event_type === "tool_call") {
    return `${details.tool_name || event.action_name || "Tool"} input: ${
      JSON.stringify(details.input ?? details.arguments ?? {})
    }`;
  }

  if (event.event_type === "tool_result") {
    if (details.error_summary) {
      return `${details.tool_name || event.action_name || "Tool"} failed: ${
        details.error_summary
      }`;
    }

    return `${details.tool_name || event.action_name || "Tool"} result: ${
      JSON.stringify(details.output ?? details.result ?? "")
    }`;
  }

  return (
    details.description ||
    details.content ||
    details.action ||
    details.message ||
    details.tool_name ||
    event.event_type ||
    "Activity recorded"
  );
}

function getEventTime(event) {
  const value = event.timestamp || event.created_at;

  if (!value) return "—";

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? String(value)
    : date.toLocaleTimeString();
}

function formatEventType(event) {
  const type = event.event_type || event.type || "EVENT";

  return type.replaceAll("_", " ").toUpperCase();
}

function Dashboard() {
  const [mode, setMode] = useState("conversation");
  const [task, setTask] = useState("");
  const [response, setResponse] = useState("");
  const [events, setEvents] = useState([]);

  const [metrics, setMetrics] = useState({
    duration: "—",
    actions: "—",
    toolCalls: "—",
    tokens: "—",
  });

  const [executionId, setExecutionId] = useState("");
  const [status, setStatus] = useState("Awaiting execution");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("workspace");

  const currentMode = modes.find((item) => item.id === mode);

  const runAgent = async () => {
    if (!task.trim() || loading) return;

    setLoading(true);
    setError("");
    setResponse("");
    setEvents([]);
    setExecutionId("");
    setStatus("Executing");

    try {
      const result = await api.post("/execute", {
        task: task.trim(),
        mode,
        rounds: 1,
      });

      const data = result.data;

      setExecutionId(data.execution_id || "");
      setStatus(data.status || "completed");

      // Convert each agent response into a separate Markdown section.
      const results = Array.isArray(data.results)
        ? data.results
        : [];

      const formattedResponses = results
        .map((item) => {
          const agentName =
            item.agent_name || item.agent || "Agent";

          const agentResponse =
            item.response || item.output || "";

          if (!agentResponse) return "";

          return `## ${agentName}\n\n${agentResponse}`;
        })
        .filter(Boolean)
        .join("\n\n---\n\n");

      setResponse(
        formattedResponses ||
          data.final_response ||
          "The execution completed, but the backend did not return response text."
      );

      // Retrieve saved events from the backend.
      let savedEvents = Array.isArray(data.events)
        ? data.events
        : [];

      if (data.execution_id) {
        try {
          const logData = await getExecutionLogs(
            data.execution_id
          );

          if (Array.isArray(logData)) {
            savedEvents = logData;
          } else if (Array.isArray(logData.events)) {
            savedEvents = logData.events;
          }
        } catch {
          // Keep the events returned by the execution endpoint.
        }
      }

      setEvents(savedEvents);

      const usage = data.usage || {};

      const agentActions = savedEvents.filter((event) =>
        (event.event_type || "").includes("agent_action")
      ).length;

      const toolCalls = savedEvents.filter((event) =>
        (event.event_type || "").includes("tool_call")
      ).length;

      setMetrics({
        duration:
          data.duration_ms != null
            ? `${(data.duration_ms / 1000).toFixed(2)}s`
            : "—",

        actions: String(agentActions),
        toolCalls: String(toolCalls),
        tokens: String(usage.total_tokens ?? "—"),
      });

      setActiveSection("workspace");
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        err.message ||
        "Could not connect to the backend.";
      const failedExecutionId =
        err.response?.headers?.["x-execution-id"] || "";

      setError(message);
      setStatus("Execution failed");
      setResponse("");
      setEvents([]);
      setExecutionId(failedExecutionId);

      if (failedExecutionId) {
        try {
          const logData = await getExecutionLogs(failedExecutionId);
          setEvents(Array.isArray(logData) ? logData : []);
        } catch (logsError) {
          const logsMessage =
            logsError.response?.data?.detail ||
            logsError.message ||
            "Unable to load execution logs.";
          setError(`${message} ${logsMessage}`);
        }
      }
    } finally {
      setLoading(false);
    }
  };

  const navigateTo = (section) => {
    setActiveSection(section);

    document.getElementById(section)?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  };

  return (
    <div className="app-shell">
      {/* SIDEBAR */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">✳</div>

          <div>
            <h2>Agent Monitor</h2>
            <p>Multi-Agent Platform</p>
          </div>
        </div>

        <div className="sidebar-status">
          <span className="status-dot"></span>
          <span>
            {loading ? "Executing..." : "Backend Connected"}
          </span>
        </div>

        <div className="nav-section">
          <p className="nav-label">NAVIGATION</p>

          {modes.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${
                mode === item.id &&
                activeSection === "workspace"
                  ? "active"
                  : ""
              }`}
              onClick={() => {
                setMode(item.id);
                setActiveSection("workspace");

                document
                  .getElementById("workspace")
                  ?.scrollIntoView({
                    behavior: "smooth",
                  });
              }}
            >
              <span className="nav-icon">{item.icon}</span>
              <span>{item.name}</span>
            </button>
          ))}
        </div>

        <div className="nav-section observability-nav">
          <p className="nav-label">OBSERVABILITY</p>

          <button
            className={`nav-item ${
              activeSection === "logs" ? "active" : ""
            }`}
            onClick={() => navigateTo("logs")}
          >
            <span className="nav-icon">◷</span>
            <span>Execution Logs</span>
          </button>

          <button
            className={`nav-item ${
              activeSection === "statistics" ? "active" : ""
            }`}
            onClick={() => navigateTo("statistics")}
          >
            <span className="nav-icon">▥</span>
            <span>Statistics</span>
          </button>
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-avatar">AI</div>

          <div>
            <strong>AI Activity Logger</strong>
            <p>Execution & Observability</p>
          </div>
        </div>
      </aside>

      {/* MAIN CONTENT */}
      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>Activity Monitor</strong>
          </div>

          <div className="topbar-right">
            <span className="preview-label">
              LIVE BACKEND
            </span>

            <div className="user-avatar">U</div>
          </div>
        </header>

        <div className="content-container">
          {/* PAGE HEADING */}
          <section className="page-heading" id="workspace">
            <div>
              <p className="eyebrow">
                MULTI-AGENT EXECUTION & OBSERVABILITY
              </p>

              <h1>AI Agent Activity Monitor</h1>

              <p className="page-description">
                Monitor agent execution, inspect tool activity
                and understand every step of your AI workflow.
              </p>
            </div>

            <div className="system-ready">
              <span className="status-dot"></span>
              {loading
                ? "Execution in progress"
                : "System Ready"}
            </div>
          </section>

          {/* WORKSPACE */}
          <section className="workspace-card">
            <div className="section-heading">
              <div>
                <p className="section-kicker">
                  AGENT WORKSPACE
                </p>
                <h2>Start a new execution</h2>
              </div>

              <span className="mode-badge">
                {currentMode.name}
              </span>
            </div>

            <div className="mode-description">
              <span className="mode-description-icon">
                {currentMode.icon}
              </span>

              <span>{currentMode.description}</span>
            </div>

            <label
              className="input-label"
              htmlFor="task-input"
            >
              Enter your task
            </label>

            <textarea
              id="task-input"
              className="task-input"
              placeholder="Ask the AI agent to perform a task..."
              value={task}
              onChange={(event) =>
                setTask(event.target.value)
              }
              rows={5}
              disabled={loading}
            />

            <div className="input-footer">
              <span>
                Describe your task in natural language.
              </span>

              <span>{task.length} characters</span>
            </div>

            <div className="workspace-actions">
              <button
                className="run-button"
                onClick={runAgent}
                disabled={!task.trim() || loading}
              >
                <span>{loading ? "◌" : "▶"}</span>

                {loading
                  ? "Running Agent..."
                  : "Run Agent"}
              </button>

              <span className="preview-note">
                {loading
                  ? "Waiting for backend response..."
                  : status}
              </span>
            </div>

            {error && (
              <p className="logs-subtitle" role="alert">
                Error: {error}
              </p>
            )}

            {executionId && (
              <p className="logs-subtitle">
                Execution ID: {executionId}
              </p>
            )}
          </section>

          {/* AGENT RESPONSE */}
          <section className="response-card">
            <div className="section-heading">
              <div>
                <p className="section-kicker">OUTPUT</p>
                <h2>Agent Response</h2>
              </div>

              <span className="response-status">
                {status}
              </span>
            </div>

            {response ? (
              <div className="response-content">
                <div className="response-icon">✳</div>

                <MarkdownRenderer content={response} />
              </div>
            ) : (
              <div className="response-placeholder">
                <div className="placeholder-icon">✧</div>

                <p>
                  {loading
                    ? "Your agent is processing the task..."
                    : "The final response will appear here after execution."}
                </p>

                <span>
                  Enter a task above and select Run Agent.
                </span>
              </div>
            )}
          </section>

          {/* STATISTICS */}
          <section
            className="statistics-section"
            id="statistics"
          >
            <div className="section-heading statistics-heading">
              <div>
                <p className="section-kicker">
                  PERFORMANCE OVERVIEW
                </p>

                <h2>Execution Statistics</h2>
              </div>

              <span className="illustrative-tag">
                Latest execution
              </span>
            </div>

            <div className="metrics-grid">
              {[
                {
                  label: "Response time",
                  value: metrics.duration,
                  icon: "◷",
                },
                {
                  label: "Agent actions",
                  value: metrics.actions,
                  icon: "✳",
                },
                {
                  label: "Tool calls",
                  value: metrics.toolCalls,
                  icon: "⌘",
                },
                {
                  label: "Tokens used",
                  value: metrics.tokens,
                  icon: "▤",
                },
              ].map((metric, index) => (
                <div
                  className="metric-card"
                  key={metric.label}
                >
                  <div
                    className={`metric-icon metric-icon-${index}`}
                  >
                    {metric.icon}
                  </div>

                  <div>
                    <p>{metric.label}</p>
                    <h3>{metric.value}</h3>
                  </div>

                  <span className="metric-index">
                    0{index + 1}
                  </span>
                </div>
              ))}
            </div>

            <p className="statistics-caption">
              Values are taken from the latest backend execution.
            </p>
          </section>

          {/* EXECUTION LOGS */}
          <section className="logs-section" id="logs">
            <div className="section-heading">
              <div>
                <p className="section-kicker">
                  EXECUTION TRACE
                </p>

                <h2>Execution Logs</h2>

                <p className="logs-subtitle">
                  A chronological view of saved agent activity.
                </p>
              </div>

              <span className="illustrative-tag">
                {events.length} events
              </span>
            </div>

            <div className="logs-table">
              <div className="logs-table-header">
                <span>EVENT</span>
                <span>ACTIVITY DESCRIPTION</span>
                <span>TIME</span>
              </div>

              {events.length > 0 ? (
                events.map((event, index) => (
                  <div
                    className="log-row"
                    key={event.id || index}
                  >
                    <div className="log-event">
                      <span
                        className={`log-icon ${
                          event.event_type === "tool_result"
                            ? event.status === "success"
                              ? "green"
                              : "orange"
                            : "green"
                        }`}
                      >
                        ✳
                      </span>

                      <strong>
                        {formatEventType(event)}
                        {event.status
                          ? ` · ${event.status.toUpperCase()}`
                          : ""}
                      </strong>
                    </div>

                    <div>
                      <p className="log-description">
                        {getEventDescription(event)}
                      </p>
                      {event.duration_ms != null && (
                        <p className="log-description">
                          Duration: {event.duration_ms} ms
                        </p>
                      )}
                    </div>

                    <span className="log-time">
                      {getEventTime(event)}
                    </span>
                  </div>
                ))
              ) : (
                <div className="response-placeholder">
                  <p>No execution events yet.</p>

                  <span>
                    Run an agent task to see its activity logs.
                  </span>
                </div>
              )}
            </div>

            <div className="logs-footer">
              <span className="status-dot"></span>

              Logs are retrieved from the backend execution endpoint.
            </div>
          </section>

          <footer className="page-footer">
            <span>AI Agent Activity Logger</span>

            <span>
              Multi-Agent Execution & Observability Platform
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}

export default Dashboard;
