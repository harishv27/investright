// Indian digit grouping (₹1,00,000) used everywhere money is shown.
export function inr(value, { decimals = 0 } = {}) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "₹0";
  const rounded = decimals ? n : Math.round(n);
  const sign = rounded < 0 ? "-" : "";
  return `${sign}₹${Math.abs(rounded).toLocaleString("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

export function fieldLabel(name) {
  return String(name).replace(/_/g, " ");
}
