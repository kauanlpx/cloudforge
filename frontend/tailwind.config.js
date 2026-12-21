/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        forge: {
          bg: "#0B1120",
          surface: "#111827",
          card: "#151F32",
          border: "#1E293B",
          deep: "#1E3A8A",
          electric: "#3B82F6",
          cyan: "#06B6D4"
        }
      }
    }
  },
  plugins: []
};
