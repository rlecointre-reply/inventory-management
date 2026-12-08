// CSV export helpers

// Escape a single value per RFC 4180 (quote when it holds a comma, quote or newline).
// Also neutralises spreadsheet formula injection: a text cell starting with = + - @
// would be executed by Excel/Sheets, so we prefix it with a single quote.
// Numbers are exempt so negative values stay numeric.
function escapeCell(value) {
  if (value === null || value === undefined) return "";
  let text = String(value);
  if (typeof value === "string" && /^[=+\-@\t\r]/.test(text)) {
    text = `'${text}`;
  }
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function toCsv(headers, rows) {
  return [headers, ...rows]
    .map((row) => row.map(escapeCell).join(","))
    .join("\r\n");
}

export function downloadCsv(filename, csv) {
  // The UTF-8 BOM makes Excel detect the encoding, otherwise Japanese text is garbled.
  const blob = new Blob(["﻿", csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
