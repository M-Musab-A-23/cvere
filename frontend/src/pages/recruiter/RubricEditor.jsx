import { useEffect, useState } from "react";
import Alert from "../../components/Alert.jsx";
import Button from "../../components/Button.jsx";

export const EVIDENCE_SOURCES = ["cv", "links", "code_repos", "publications", "certifications", "interview"];
const LEVELS = [1, 2, 3, 4, 5];
const GENERIC_ANCHORS = [
  "No relevant evidence is found.",
  "Weak or indirect evidence; claims are stated without detail.",
  "Some relevant evidence with limited depth or scope.",
  "Clear, specific evidence of solid work in this area.",
  "Strong, specific and verifiable evidence of sustained, high-quality work in this area.",
];

const slug = (value) => value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

function toRows(dimensions) {
  return dimensions.map((d) => ({
    key: d.key,
    name: d.name,
    description: d.description,
    weight: String(d.weight),
    must_have: !!d.must_have,
    evidence_sources: d.evidence_sources ?? [],
    anchors: LEVELS.map((level) => d.anchors?.find((a) => a.level === level)?.description ?? ""),
  }));
}

export function weightTotal(rows) {
  return rows.reduce((sum, r) => sum + (Number.parseFloat(r.weight) || 0), 0);
}

// Editable table of rubric dimensions. Read-only for approved versions.
export default function RubricEditor({ rubric, readOnly = false, onSave, saving = false }) {
  const [rows, setRows] = useState(() => toRows(rubric.dimensions));
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setRows(toRows(rubric.dimensions));
    setDirty(false);
  }, [rubric.id, rubric.dimensions]);

  const total = weightTotal(rows);
  const change = (index, patch) => {
    setRows((rs) => rs.map((r, i) => (i === index ? { ...r, ...patch } : r)));
    setDirty(true);
  };
  const toggleSource = (index, source) => {
    const current = rows[index].evidence_sources;
    change(index, {
      evidence_sources: current.includes(source)
        ? current.filter((s) => s !== source)
        : [...current, source],
    });
  };
  const setAnchor = (index, level, text) =>
    change(index, { anchors: rows[index].anchors.map((a, i) => (i === level - 1 ? text : a)) });
  const remove = (index) => {
    setRows((rs) => rs.filter((_, i) => i !== index));
    setDirty(true);
  };
  const add = () => {
    setRows((rs) => [
      ...rs,
      {
        key: "",
        name: "",
        description: "",
        weight: "1",
        must_have: false,
        evidence_sources: ["cv"],
        anchors: [...GENERIC_ANCHORS],
      },
    ]);
    setDirty(true);
  };

  function save() {
    onSave({
      dimensions: rows.map((r, i) => ({
        key: r.key || slug(r.name) || `dimension_${i + 1}`,
        name: r.name.trim(),
        description: r.description.trim(),
        weight: Number.parseFloat(r.weight) || 0,
        must_have: r.must_have,
        evidence_sources: r.evidence_sources,
        anchors: LEVELS.map((level, j) => ({ level, description: r.anchors[j].trim() })),
      })),
      notes: rubric.notes ?? [],
    });
  }

  return (
    <div>
      {rubric.warnings?.length > 0 && (
        <Alert variant="warning" title="Review these warnings before approving">
          <ul>
            {rubric.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Alert>
      )}
      <div className="table-wrap">
        <table className="data">
          <thead>
            <tr>
              <th scope="col">Name and description</th>
              <th scope="col">Weight</th>
              <th scope="col">Must have</th>
              <th scope="col">Evidence sources</th>
              {!readOnly && <th scope="col">Remove</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                <td>
                  <label className="visually-hidden" htmlFor={`name-${i}`}>
                    Dimension {i + 1} name
                  </label>
                  <input
                    id={`name-${i}`}
                    type="text"
                    value={row.name}
                    readOnly={readOnly}
                    onChange={(e) => change(i, { name: e.target.value })}
                  />
                  <label className="visually-hidden" htmlFor={`desc-${i}`}>
                    Dimension {i + 1} description
                  </label>
                  <textarea
                    id={`desc-${i}`}
                    value={row.description}
                    readOnly={readOnly}
                    onChange={(e) => change(i, { description: e.target.value })}
                  />
                  <details>
                    <summary>Anchors 1 to 5</summary>
                    <div className="anchors">
                      {LEVELS.map((level) => (
                        <div key={level}>
                          <label htmlFor={`anchor-${i}-${level}`}>Level {level}</label>
                          <textarea
                            id={`anchor-${i}-${level}`}
                            value={row.anchors[level - 1]}
                            readOnly={readOnly}
                            onChange={(e) => setAnchor(i, level, e.target.value)}
                          />
                        </div>
                      ))}
                    </div>
                  </details>
                </td>
                <td>
                  <label className="visually-hidden" htmlFor={`weight-${i}`}>
                    Dimension {i + 1} weight
                  </label>
                  <input
                    id={`weight-${i}`}
                    type="number"
                    min="0"
                    step="any"
                    value={row.weight}
                    readOnly={readOnly}
                    onChange={(e) => change(i, { weight: e.target.value })}
                  />
                </td>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`Dimension ${i + 1} must have`}
                    checked={row.must_have}
                    disabled={readOnly}
                    onChange={(e) => change(i, { must_have: e.target.checked })}
                  />
                </td>
                <td>
                  <div className="sources">
                    {EVIDENCE_SOURCES.map((source) => (
                      <label key={source}>
                        <input
                          type="checkbox"
                          checked={row.evidence_sources.includes(source)}
                          disabled={readOnly}
                          onChange={() => toggleSource(i, source)}
                        />
                        {source}
                      </label>
                    ))}
                  </div>
                </td>
                {!readOnly && (
                  <td>
                    <Button variant="danger" small onClick={() => remove(i)} aria-label={`Remove dimension ${i + 1}`}>
                      Remove
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="weight-total" data-testid="weight-total">
        Weight total: {total.toFixed(2)}
        {!readOnly && <span className="muted"> (normalised to 1.00 when you save)</span>}
      </p>
      {!readOnly && (
        <div className="btn-row">
          <Button variant="secondary" onClick={add}>
            Add dimension
          </Button>
          <Button onClick={save} busy={saving} disabled={!dirty || rows.length === 0}>
            Save changes
          </Button>
        </div>
      )}
    </div>
  );
}
