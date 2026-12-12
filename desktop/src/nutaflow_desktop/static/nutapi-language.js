/* Shared NutAPI navigation and action labels. API identifiers and example data stay as supplied. */
(() => {
  const language = window.NutaStackLanguage;
  const labels = {
    de: ['Abfrage bauen', 'Ressource', 'API-Aufruf', 'Kopieren', 'Ergebnisse', 'Zurück zu NutaStack'],
    en: ['Build query', 'Resource', 'API request', 'Copy', 'Results', 'Back to NutaStack'],
    fr: ['Créer une requête', 'Ressource', 'Requête API', 'Copier', 'Résultats', 'Retour à NutaStack'],
    es: ['Crear consulta', 'Recurso', 'Solicitud API', 'Copiar', 'Resultados', 'Volver a NutaStack'],
    it: ['Crea query', 'Risorsa', 'Richiesta API', 'Copia', 'Risultati', 'Torna a NutaStack'],
    pt: ['Criar consulta', 'Recurso', 'Pedido à API', 'Copiar', 'Resultados', 'Voltar ao NutaStack'],
    nl: ['Query maken', 'Resource', 'API-verzoek', 'Kopiëren', 'Resultaten', 'Terug naar NutaStack'],
    pl: ['Utwórz zapytanie', 'Zasób', 'Żądanie API', 'Kopiuj', 'Wyniki', 'Wróć do NutaStack'],
    cs: ['Sestavit dotaz', 'Zdroj', 'Požadavek API', 'Kopírovat', 'Výsledky', 'Zpět na NutaStack'],
    sv: ['Skapa fråga', 'Resurs', 'API-anrop', 'Kopiera', 'Resultat', 'Tillbaka till NutaStack'],
    da: ['Opret forespørgsel', 'Ressource', 'API-kald', 'Kopiér', 'Resultater', 'Tilbage til NutaStack'],
    fi: ['Luo kysely', 'Resurssi', 'API-pyyntö', 'Kopioi', 'Tulokset', 'Takaisin NutaStackiin'],
    el: ['Δημιουργία ερωτήματος', 'Πόρος', 'Αίτημα API', 'Αντιγραφή', 'Αποτελέσματα', 'Πίσω στο NutaStack'],
    ro: ['Creează interogarea', 'Resursă', 'Cerere API', 'Copiază', 'Rezultate', 'Înapoi la NutaStack'],
    hu: ['Lekérdezés létrehozása', 'Erőforrás', 'API-kérés', 'Másolás', 'Eredmények', 'Vissza a NutaStackhez'],
    uk: ['Створити запит', 'Ресурс', 'Запит API', 'Копіювати', 'Результати', 'Назад до NutaStack'],
    tr: ['Sorgu oluştur', 'Kaynak', 'API isteği', 'Kopyala', 'Sonuçlar', 'NutaStack’e dön'],
    ru: ['Создать запрос', 'Ресурс', 'Запрос API', 'Копировать', 'Результаты', 'Назад к NutaStack'],
    zh: ['构建查询', '资源', 'API 请求', '复制', '结果', '返回 NutaStack'],
  };
  const names = ['build', 'resource', 'request', 'copy', 'results', 'home'];
  function render() {
    const code = language.get() === 'hes' ? 'de' : language.get();
    const messages = labels[code] ?? labels.en;
    for (const element of document.querySelectorAll('[data-nutapi-locale]')) {
      const index = names.indexOf(element.dataset.nutapiLocale);
      if (index >= 0) {
        element.textContent = messages[index];
        element.lang = code;
      }
    }
  }
  window.addEventListener('nutastack-language-change', render);
  document.addEventListener('DOMContentLoaded', render);
})();
