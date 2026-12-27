exports.handler = async (event) => {
  if (event.httpMethod !== "POST") {
    return { statusCode: 405, body: "Method Not Allowed" };
  }

  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    return {
      statusCode: 500,
      body: JSON.stringify({ error: "Netlify 환경변수에 GEMINI_API_KEY가 설정되지 않았습니다." })
    };
  }

  try {
    const { prompt } = JSON.parse(event.body);
    const models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"];
    let lastError = "";

    for (const model of models) {
      const res = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contents: [{ parts: [{ text: prompt }] }],
            generationConfig: { responseMimeType: "application/json" }
          })
        }
      );

      if (res.ok) {
        const data = await res.json();
        const text = data.candidates?.[0]?.content?.parts?.[0]?.text || "{}";
        return {
          statusCode: 200,
          headers: { "Content-Type": "application/json" },
          body: text
        };
      }
      lastError = await res.text();
    }

    return { statusCode: 502, body: JSON.stringify({ error: lastError }) };
  } catch (err) {
    return { statusCode: 500, body: JSON.stringify({ error: err.message }) };
  }
};
