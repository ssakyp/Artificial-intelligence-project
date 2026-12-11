const SIMULATE_ENDPOINT = "/api/simulate";
const JSON_CONTENT_TYPE = "application/json";

export async function fetchSimulation(scenario) {
  const response = await requestSimulation(scenario);
  const body = await readJsonBody(response);
  if (!response.ok) throw new Error(body?.error ?? `The simulation server answered with status ${response.status}.`);
  if (!isSimulationResult(body)) throw new Error("The simulation server sent a response this page can't read.");
  return body;
}

async function requestSimulation(scenario) {
  try {
    return await fetch(`${SIMULATE_ENDPOINT}?${new URLSearchParams(scenario)}`);
  } catch (error) {
    throw new Error("Couldn't reach the simulation server. Check that server.py is still running.", { cause: error });
  }
}

async function readJsonBody(response) {
  const isJson = response.headers.get("Content-Type")?.includes(JSON_CONTENT_TYPE) ?? false;
  return isJson ? response.json() : null;
}

function isSimulationResult(body) {
  return [body?.selected, body?.baseline].every(
    (trace) => Array.isArray(trace?.orders) && Array.isArray(trace?.drivers) && Array.isArray(trace?.trips),
  );
}
