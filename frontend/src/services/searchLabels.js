const operators = { gt: ">", lt: "<", gte: "≥", lte: "≤", exact: "=", range: "between" };

function label([key, value]) {
  const name = key === "pwd" ? "Disability" : key.replaceAll("_", " ");
  const display = Array.isArray(value)
    ? value.map(([op, n]) => operators[op] + " " + (Array.isArray(n) ? n.join(" and ") : n)).join(", ")
    : value === true ? "yes" : value;
  return name + " " + display;
}

export function describeSearch(data) {
  return [
    ...Object.entries(data.interpreted_filters || {}).map(label),
    ...Object.entries(data.student_attributes || {}).map(pair => "Your " + label(pair)),
    ...(data.warnings || []),
  ];
}
