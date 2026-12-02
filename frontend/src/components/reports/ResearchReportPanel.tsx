import {
  Children,
  isValidElement,
  useMemo,
  useState,
  type ReactElement,
  type ReactNode,
} from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowDown, ArrowUp, Search } from "lucide-react";
import "./ResearchReportPanel.css";

type MarkdownElementProps = { children?: ReactNode };
type SortState = { column: number; direction: "asc" | "desc" } | null;

function childElements(node: ReactNode, type: string): ReactElement<MarkdownElementProps>[] {
  return Children.toArray(node).filter(
    (child): child is ReactElement<MarkdownElementProps> =>
      isValidElement<MarkdownElementProps>(child) && child.type === type,
  );
}

function nodeText(node: ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(nodeText).join("");
  if (isValidElement<MarkdownElementProps>(node)) return nodeText(node.props.children);
  return "";
}

function tableRows(section: ReactElement<MarkdownElementProps> | undefined): string[][] {
  if (!section) return [];
  return childElements(section.props.children, "tr").map((row) =>
    Children.toArray(row.props.children)
      .filter((cell): cell is ReactElement<MarkdownElementProps> => isValidElement<MarkdownElementProps>(cell))
      .map((cell) => nodeText(cell.props.children).trim()),
  );
}

function compareValues(left: string, right: string): number {
  const normalize = (value: string) => value.replace(/[,%£$€₹]/g, "").replace(/,/g, "").trim();
  const leftNumber = Number(normalize(left));
  const rightNumber = Number(normalize(right));
  if (Number.isFinite(leftNumber) && Number.isFinite(rightNumber) && normalize(left) && normalize(right)) {
    return leftNumber - rightNumber;
  }
  return left.localeCompare(right, undefined, { numeric: true, sensitivity: "base" });
}


/**
 * Some persisted/streamed report snapshots arrive with Markdown table rows
 * flattened into one line (for example `| header ||---|---|| value |`).
 * Restore row boundaries before GFM parsing so users see real tables, not pipes.
 */
function normalizeReportMarkdown(report: string): string {
  let normalized = report.replace(/\r\n?/g, "\n");

  // Handle JSON-escaped line endings from older persisted report snapshots.
  if (!normalized.includes("\n") && normalized.includes("\\n")) {
    normalized = normalized.replace(/\\r\\n/g, "\n").replace(/\\n/g, "\n");
  }

  return normalized
    .split("\n")
    .flatMap((line) => {
      // Only rewrite collapsed lines that clearly contain a Markdown table
      // delimiter. This avoids changing ordinary prose containing `||`.
      if (!line.includes("||") || !/\|\s*:?-{3,}/.test(line)) return [line];
      return line.replace(/\|\s*\|\s*(?=(?::?-{3,})|[^|])/g, "|\n|").split("\n");
    })
    .join("\n");
}

function InteractiveReportTable({ children }: MarkdownElementProps) {
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<SortState>(null);
  const sections = Children.toArray(children).filter(
    (child): child is ReactElement<MarkdownElementProps> => isValidElement<MarkdownElementProps>(child),
  );
  const head = sections.find((section) => section.type === "thead");
  const body = sections.find((section) => section.type === "tbody");
  const headerRow = head ? childElements(head.props.children, "tr")[0] : undefined;
  const headers = headerRow
    ? Children.toArray(headerRow.props.children)
        .filter((cell): cell is ReactElement<MarkdownElementProps> => isValidElement<MarkdownElementProps>(cell))
        .map((cell) => nodeText(cell.props.children).trim())
    : [];
  const rows = tableRows(body);

  const visibleRows = useMemo(() => {
    const normalizedFilter = filter.trim().toLocaleLowerCase();
    let next = rows.filter((row) => !normalizedFilter || row.join(" ").toLocaleLowerCase().includes(normalizedFilter));
    if (sort) {
      next = [...next].sort((left, right) => {
        const result = compareValues(left[sort.column] ?? "", right[sort.column] ?? "");
        return sort.direction === "asc" ? result : -result;
      });
    }
    return next;
  }, [filter, rows, sort]);

  if (headers.length === 0) return <div className="research-report-table-wrap"><table>{children}</table></div>;

  return (
    <section className="research-report-table-card" aria-label="Interactive report table">
      <div className="research-report-table-toolbar">
        <label className="research-report-table-search">
          <Search size={14} aria-hidden="true" />
          <input
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            placeholder="Search this table"
            aria-label="Search table rows"
          />
        </label>
        <span>{visibleRows.length.toLocaleString()} of {rows.length.toLocaleString()} rows</span>
      </div>
      <div className="research-report-table-scroll">
        <table>
          <thead>
            <tr>
              {headers.map((header, index) => (
                <th key={`${header}-${index}`} aria-sort={sort?.column === index ? (sort.direction === "asc" ? "ascending" : "descending") : "none"}>
                  <button
                    type="button"
                    onClick={() => setSort((current) => current?.column === index
                      ? { column: index, direction: current.direction === "asc" ? "desc" : "asc" }
                      : { column: index, direction: "asc" })}
                    title={`Sort by ${header}`}
                  >
                    {header}
                    {sort?.column === index && (sort.direction === "asc" ? <ArrowUp size={12} /> : <ArrowDown size={12} />)}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row, rowIndex) => (
              <tr key={`row-${rowIndex}`}>
                {headers.map((_, cellIndex) => <td key={`cell-${rowIndex}-${cellIndex}`}>{row[cellIndex] ?? "—"}</td>)}
              </tr>
            ))}
            {visibleRows.length === 0 && <tr><td className="research-report-empty" colSpan={headers.length}>No rows match your search.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const reportComponents: Components = {
  table: ({ children }) => <InteractiveReportTable>{children}</InteractiveReportTable>,
  a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>,
};

export default function ResearchReportPanel({ report, streaming = false }: { report: string; streaming?: boolean }) {
  return (
    <section className={`research-report-panel${streaming ? " is-streaming" : ""}`} aria-label="Research report">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={reportComponents}>
        {normalizeReportMarkdown(report)}
      </ReactMarkdown>
      {streaming && <span className="research-report-streaming"><span /> Writing your report…</span>}
    </section>
  );
}
