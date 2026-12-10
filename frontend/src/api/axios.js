import axios from "axios";

// The backend's address. Set VITE_API_URL when building for a hosted site (on Vercel: Project
// Settings > Environment Variables), e.g. https://3-105-12-34.sslip.io. Local development uses
// http://localhost:8000 when it is not set.
const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

const api = axios.create({
  baseURL: API_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

export default api;
