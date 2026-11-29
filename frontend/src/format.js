// All times are UTC (docs/assumptions.md), so display them in UTC and say so.
const dateFmt = new Intl.DateTimeFormat("en-US", {
  weekday: "short",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});
const timeFmt = new Intl.DateTimeFormat("en-US", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: "UTC",
});

export const formatDate = (iso) => dateFmt.format(new Date(iso));
export const formatTime = (iso) => `${timeFmt.format(new Date(iso))} UTC`;
export const formatDateTime = (iso) => `${formatDate(iso)}, ${formatTime(iso)}`;
