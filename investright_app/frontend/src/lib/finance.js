// Goal planner maths: future value of a monthly SIP, and the SIP needed for a target.
// Illustration only; it assumes a constant annual return.
export function planGoal({ target, years, annualReturnPct, monthlySip }) {
  const months = Math.max(0, Math.round(years * 12));
  if (months === 0) return { corpus: 0, requiredSip: 0 };

  const rate = annualReturnPct / 100 / 12;
  if (rate === 0) {
    return { corpus: monthlySip * months, requiredSip: target / months };
  }
  const growth = (Math.pow(1 + rate, months) - 1) / rate;
  return { corpus: monthlySip * growth, requiredSip: target / growth };
}
