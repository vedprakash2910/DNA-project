const API_BASE_URL = import.meta.env.VITE_API_URL || "/api";

function computeMutationsLocally(reference, sample) {
  const results = [];
  const maxLength = Math.max(reference.length, sample.length);

  for (let i = 0; i < maxLength; i++) {
    const original = reference[i] || "-";
    const mutated = sample[i] || "-";

    if (original !== mutated) {
      let type = "Substitution";

      if (original === "-") {
        type = "Insertion";
      } else if (mutated === "-") {
        type = "Deletion";
      }

      results.push({
        type,
        position: i + 1,
        original,
        mutated,
      });
    }
  }

  return results;
}


export async function analyzeSequences(reference, sample) {
  try {
    const response = await fetch(`${API_BASE_URL}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reference, sample }),
    });

    if (!response.ok) {
      throw new Error(`Server responded with status ${response.status}`);
    }

    const data = await response.json();

   
    return Array.isArray(data) ? data : data.mutations ?? [];
  } catch (err) {
    console.warn(
      "DNA analysis API unavailable, falling back to local computation:",
      err.message
    );
    return computeMutationsLocally(reference, sample);
  }
}
