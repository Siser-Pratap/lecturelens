import { useEffect, useState } from "react";

const API_URL = "http://localhost:8000";

export default function App() {
  const [status, setStatus] = useState("checking...");

  useEffect(() => {
    fetch(`${API_URL}/health`)
      .then((res) => res.json())
      .then((data) => setStatus(data.status))
      .catch(() => setStatus("backend not reachable"));
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center">
      <div className="text-center">
        <h1 className="text-4xl font-bold text-slate-900">LectureLens</h1>
        <p className="mt-2 text-slate-600">Chat with any lecture video</p>
        <p className="mt-6 text-sm">
          Backend status:{" "}
          <span className={status === "ok" ? "text-green-600 font-semibold" : "text-red-600 font-semibold"}>
            {status}
          </span>
        </p>
      </div>
    </div>
  );
}
