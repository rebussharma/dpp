// Movie posters live in frontend/assets/images/ and are bundled by Vite (not stored in the DB).
// A poster matches a movie when its file name equals the title, ignoring case, spaces and
// punctuation: "rrr.jpeg" -> "RRR", "baahubali.jpg" -> "Baahubali".
const files = import.meta.glob("../assets/images/*.{jpg,jpeg,png,webp}", {
  eager: true,
  import: "default",
});

const normalize = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");

const posters = new Map(
  Object.entries(files).map(([path, url]) => [
    normalize(path.split("/").pop().replace(/\.[^.]+$/, "")),
    url,
  ]),
);

export const posterFor = (title) => posters.get(normalize(title)) ?? null;
