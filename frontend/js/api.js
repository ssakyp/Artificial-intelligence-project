const SIMULATE_ENDPOINT = "/api/simulate";
const WHATIF_ENDPOINT = "/api/whatif";
const BENCHMARK_ENDPOINT = "/api/benchmark";
const RESEARCH_ENDPOINT = "/api/research";
const TRAIN_STREAM_ENDPOINT = "/api/train_stream";
const JSON_CONTENT_TYPE = "application/json";

export async function fetchSimulation(scenario) {
  const response = await requestJson(`${SIMULATE_ENDPOINT}?${new URLSearchParams(scenario)}`);
  if (!isSimulationResult(response)) {
    throw new Error("The simulation server sent a response this page can't read.");
  }
  return response;
}

export async function fetchWhatIf(payload) {
  return requestJson(WHATIF_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": JSON_CONTENT_TYPE },
    body: JSON.stringify(payload),
  });
}

export async function fetchBenchmark(payload) {
  return requestJson(BENCHMARK_ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": JSON_CONTENT_TYPE },
    body: JSON.stringify(payload),
  });
}

export async function fetchResearchData() {
  return requestJson(RESEARCH_ENDPOINT);
}

export function streamLiveTraining(params, { onStart, onProgress, onDone, onError }) {
  const url = `${TRAIN_STREAM_ENDPOINT}?${new URLSearchParams(params)}`;
  const source = new EventSource(url);
  let finished = false;

  source.addEventListener("start", (evt) => {
    try { onStart?.(JSON.parse(evt.data)); } catch (err) { onError?.(err); }
  });
  source.addEventListener("progress", (evt) => {
    try { onProgress?.(JSON.parse(evt.data)); } catch (err) { onError?.(err); }
  });
  source.addEventListener("done", (evt) => {
    finished = true;
    source.close();
    try { onDone?.(JSON.parse(evt.data)); } catch (err) { onError?.(err); }
  });
  source.onerror = () => {
    if (finished) return;
    source.close();
    onError?.(new Error("Live training stream disconnected. Check that server.py is running."));
  };
  return () => {
    finished = true;
    source.close();
  };
}

async function requestJson(url, options = {}) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    throw new Error("Couldn't reach the simulation server. Check that server.py is still running.", { cause: error });
  }
  const isJson = response.headers.get("Content-Type")?.includes(JSON_CONTENT_TYPE) ?? false;
  const body = isJson ? await response.json() : null;
  if (!response.ok) {
    throw new Error(body?.error ?? `The simulation server answered with status ${response.status}.`);
  }
  return body;
}

function isSimulationResult(body) {
  return [body?.selected, body?.baseline].every(
    (trace) => Array.isArray(trace?.orders) && Array.isArray(trace?.drivers) && Array.isArray(trace?.trips),
  );
}
