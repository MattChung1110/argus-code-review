// 法文、德文、西班牙文、葡萄牙文(巴西)的單數(R1-1):「%1 個檔案」翻成「%1 fichiers」,數字是 1 時要寫「1 fichier」。
// 只有一個數字的句子用 Qt 的 qsTr("%n …", "", n)(翻譯檔寫成 [單數, 複數]);一句裡有好幾個數字的句子
// (「%1 個檔案,%2 條依賴」)在介面用 Constants.plural() 包起來,由這裡的表換:
//   數字 1 後面接著的一串詞,只要每一段都在表裡,就一段一段換成單數(名詞、跟著名詞變化的形容詞、主詞是這個數字的動詞)。
//   鍵可以是好幾個字(「ont été modifiés」→「a été modifié」),長的先比;不在表裡的詞就停,後面不動。
//   德文的形容詞跟著名詞的性別變化,所以「neue Befunde」整組寫成一個鍵。
//   主詞不是這個數字的動詞(「Von 1 öffentlichen Funktionen haben 2 …」)要連同前面的名詞寫成一個鍵,動詞照原樣。
// zero:法文的 0 也用單數(0 fichier),和 Qt 的規則一樣。日文、韓文沒有單複數,不在這裡;英文用 Constants.pluralNouns。
// 內容是 JSON(tests/test_gen038_r1_singulars.py 讀它,檢查每一句翻譯裡數字後面的詞都在表裡或列為不用換)。
.pragma library

var tables = {
    "fr": {
        "zero": true,
        "words": {
            "analyses": "analyse", "consécutives": "consécutive", "anciens fichiers": "ancien fichier",
            "autres": "autre", "bogues": "bogue", "manqués": "manqué", "constats": "constat",
            "non marqués": "non marqué", "boutons": "bouton", "candidates": "candidate",
            "problématiques": "problématique", "sûrs": "sûr", "cellules": "cellule",
            "sont des dépendances circulaires": "est une dépendance circulaire", "clés étrangères": "clé étrangère",
            "colonnes": "colonne", "importés": "importé", "dépendances": "dépendance", "ajoutées": "ajoutée",
            "ajoutés": "ajouté", "détectés": "détecté", "emplacements": "emplacement", "similaires": "similaire",
            "trouvés": "trouvé", "enregistrements": "enregistrement", "entrées": "entrée", "exécutées": "exécutée",
            "fausses": "fausse", "faux positifs": "faux positif", "fichiers": "fichier", "correspondent": "correspond",
            "dessinés": "dessiné", "diffèrent": "diffère", "inchangés": "inchangé",
            "inchangés, non renvoyés": "inchangé, non renvoyé", "supplémentaires": "supplémentaire",
            "supprimés": "supprimé", "fonctions": "fonction", "fonctions et classes": "fonction ou classe",
            "fonctions aux noms correspondants": "fonction au nom correspondant",
            "la lisent ou l'écrivent": "la lit ou l'écrit", "lisent ou écrivent": "lit ou écrit",
            "ont toutes été réellement exécutées": "a été réellement exécutée",
            "peuvent être testées": "peut être testée", "publiques": "publique", "heures": "heure", "jetons": "jeton",
            "jeux": "jeu", "donnent": "donne", "ont été réexécutés": "a été réexécuté", "jours": "jour",
            "ouvrés": "ouvré", "liens": "lien", "lignes": "ligne", "inchangées": "inchangée",
            "non renvoyées": "non renvoyée", "modifiées": "modifiée", "affectent": "affecte",
            "non affichées": "non affichée", "lots": "lot", "milliers": "millier", "minutes": "minute",
            "modules": "module", "méthodes": "méthode", "n'ont pas été exécutées": "n'a pas été exécutée",
            "n'ont jamais été exécutées": "n'a jamais été exécutée", "ne le sont": "ne l'est",
            "ne s'appliquent": "ne s'applique", "ne s'exécuteront": "ne s'exécutera",
            "nouveaux problèmes": "nouveau problème", "nécessitent": "nécessite", "ont": "a",
            "ont réellement été exécutées": "a réellement été exécutée", "ont été demandées": "a été demandée",
            "ont été modifiés": "a été modifié", "outils": "outil", "points": "point", "problèmes": "problème",
            "assignés": "assigné", "confirmés": "confirmé", "non résolus": "non résolu", "critiques": "critique",
            "ne sont pas résolus": "n'est pas résolu", "signalés comme corrigés": "signalé comme corrigé",
            "à traiter trouvés": "à traiter trouvé", "proposées mais non adoptées": "proposée mais non adoptée",
            "risques": "risque", "acceptés": "accepté", "routes": "route", "règles": "règle", "intégrées": "intégrée",
            "réponses": "réponse", "résolus": "résolu", "secondes": "seconde", "tables": "table",
            "construites": "construite", "tours": "tour", "transmettent": "transmet", "types": "type",
            "désactivés": "désactivé", "tâches": "tâche", "exportées": "exportée", "exportés": "exporté",
            "utiles": "utile", "versions": "version", "vérifications": "vérification", "applicables": "applicable",
            "échecs": "échec", "éléments": "élément", "demandent": "demande", "liés": "lié", "sont": "est",
            "fichiers supplémentaires avec peu d'accès aux données ne sont pas dessinés": "fichier supplémentaire avec peu d'accès aux données n'est pas dessiné",
            "fichiers supplémentaires avec peu de dépendances ne sont pas dessinés": "fichier supplémentaire avec peu de dépendances n'est pas dessiné",
            "donnent des résultats différents à chaque fois et ne sont pas comparés": "donne des résultats différents à chaque fois et n'est pas comparé",
            "ont dépassé la limite de temps et sont laissés": "a dépassé la limite de temps et est laissé",
            "lots de correction exportés": "lot de correction exporté",
            "autres fichiers n'ont pas été modifiés eux-mêmes mais importent": "autre fichier n'a pas été modifié lui-même mais importe"
        }
    },
    "de": {
        "words": {
            "Abhängigkeiten": "Abhängigkeit", "akzeptierte Risiken": "akzeptiertes Risiko", "sind": "ist",
            "alte Dateien": "alte Datei", "Antworten": "Antwort", "Arbeitstage": "Arbeitstag", "Arten": "Art",
            "aufeinanderfolgenden Scans": "aufeinanderfolgenden Scan", "Aufgaben": "Aufgabe", "Befunde": "Befund",
            "Behebungspakete": "Behebungspaket", "brauchen": "braucht", "Codedateien": "Codedatei",
            "Codezeilen": "Codezeile", "Dateien": "Datei", "hängen": "hängt", "passen": "passt", "weichen": "weicht",
            "wurden": "wurde", "davon haben": "davon hat", "Einträge": "Eintrag", "Fehlalarme": "Fehlalarm",
            "Funktionen": "Funktion", "haben": "hat", "können": "kann", "lesen oder schreiben": "liest oder schreibt",
            "Funktionen und Klassen": "Funktion oder Klasse", "gelten": "gilt", "geänderte Zeilen": "geänderte Zeile",
            "betreffen": "betrifft", "hochriskante Befunde": "hochriskanter Befund",
            "importierte Befunde löschen": "importierten Befund löschen", "integrierte Regeln": "integrierte Regel",
            "Kandidaten": "Kandidat", "KI-Erkennungsmethoden": "KI-Erkennungsmethode", "KI-Prüfregeln": "KI-Prüfregel",
            "laufen": "läuft", "liefen": "lief", "Minuten": "Minute", "Module": "Modul", "werden": "wird",
            "neue Befunde": "neuer Befund", "neuen Befunde anzeigen": "neuen Befund anzeigen",
            "offene Befunde": "offener Befund", "offene bestätigte Befunde": "offener bestätigter Befund",
            "offene kritische Befunde": "offener kritischer Befund", "problematische Fälle": "problematischer Fall",
            "Prüfungen": "Prüfung", "Punkte": "Punkt", "Regelprüfungen": "Regelprüfung", "Routen": "Route",
            "Runden": "Runde", "Scans": "Scan", "Schaltflächen": "Schaltfläche", "Sekunden": "Sekunde",
            "sichere Fälle": "sicherer Fall", "Spalten": "Spalte", "Stellen": "Stelle", "Stunden": "Stunde",
            "Sätze": "Satz", "liefern": "liefert", "Tabellen": "Tabelle", "Tage": "Tag", "Tagen": "Tag",
            "Testfunktionen": "Testfunktion", "Testzeilen": "Testzeile", "Tokens": "Token", "Tools": "Tool",
            "treffen": "trifft", "unveränderte Dateien verwendeten": "unveränderte Datei verwendete",
            "unveränderte Zeilen": "unveränderte Zeile", "Verbindungen": "Verbindung", "Versionen": "Version",
            "verwandte Einträge": "verwandter Eintrag", "weitere Dateien": "weitere Datei",
            "weitere Spalten": "weitere Spalte", "weitere verpasste Fehler lösten": "weiterer verpasster Fehler löste",
            "weitere Zeilen": "weitere Zeile", "weitere": "weitere", "Zeilen": "Zeile", "Zellen": "Zelle",
            "liegen": "liegt", "sind zirkuläre Abhängigkeiten": "ist eine zirkuläre Abhängigkeit",
            "zutreffende Prüfungen": "zutreffende Prüfung", "ähnliche Stellen": "ähnliche Stelle",
            "überfällige Befunde": "überfälliger Befund", "öffentlichen Funktionen": "öffentlichen Funktion",
            "liefern jedes Mal andere Ergebnisse und werden": "liefert jedes Mal andere Ergebnisse und wird",
            "haben das Zeitlimit überschritten und bleiben": "hat das Zeitlimit überschritten und bleibt",
            "weitere Dateien mit wenig Datenzugriff werden": "weitere Datei mit wenig Datenzugriff wird",
            "weitere Dateien mit wenigen Abhängigkeiten werden": "weitere Datei mit wenigen Abhängigkeiten wird",
            "weitere Dateien wurden selbst nicht geändert, importieren": "weitere Datei wurde selbst nicht geändert, importiert",
            "Dateien mit den meisten Zeilen werden": "Datei mit den meisten Zeilen wird",
            "haben Befunde gefunden": "hat Befunde gefunden", "davon haben Befunde": "davon hat Befunde"
        }
    },
    "es": {
        "words": {
            "archivos": "archivo", "antiguos": "antiguo", "añadidos": "añadido", "coinciden": "coincide",
            "dependen": "depende", "dibujados": "dibujado", "difieren": "difiere", "eliminados": "eliminado",
            "botones": "botón", "candidatos": "candidato", "casos": "caso", "problemáticos": "problemático",
            "seguros": "seguro", "celdas": "celda", "están": "está",
            "son dependencias circulares": "es una dependencia circular", "claves foráneas": "clave foránea",
            "columnas": "columna", "comprobaciones": "comprobación", "aplicables": "aplicable",
            "ejecutadas": "ejecutada", "conjuntos": "conjunto", "dan": "da", "superaron": "superó",
            "de ellas tienen": "de ellas tiene", "de las cuales pasan": "de las cuales pasa",
            "dependencias": "dependencia", "añadidas": "añadida", "detectados": "detectado", "días": "día",
            "laborables": "laborable", "elementos": "elemento", "requieren": "requiere", "relacionados": "relacionado",
            "encontraron": "encontró", "enlaces": "enlace", "entradas": "entrada",
            "errores no detectados más generaron": "error no detectado más generó", "fallidas": "fallida",
            "falsos positivos": "falso positivo", "funciones": "función", "funciones y clases": "función o clase",
            "la leen o escriben": "la lee o escribe", "leen o escriben": "lee o escribe", "públicas": "pública",
            "tienen": "tiene", "se ejecutaron": "se ejecutó", "se pueden": "se puede", "hallazgos": "hallazgo",
            "importados": "importado", "vencidos": "vencido", "herramientas": "herramienta", "fallaron": "falló",
            "horas": "hora", "incorrectas": "incorrecta", "lotes": "lote", "lugares": "lugar", "similares": "similar",
            "líneas": "línea", "modificadas": "modificada", "afectan": "afecta", "más no mostradas": "más no mostrada",
            "minutos": "minuto", "más no se dibujan": "más no se dibuja", "métodos": "método", "módulos": "módulo",
            "no aplican": "no aplica", "no se ejecutaron": "no se ejecutó", "no se ejecutarán": "no se ejecutará",
            "nunca se ejecutaron": "nunca se ejecutó", "paquetes": "paquete", "exportados": "exportado",
            "problemas": "problema", "asignados": "asignado", "confirmados": "confirmado", "críticos": "crítico",
            "informados como corregidos": "informado como corregido", "llevan": "lleva", "nuevos": "nuevo",
            "pendientes": "pendiente", "propuestos pero no adoptados": "propuesto pero no adoptado", "puntos": "punto",
            "registros": "registro", "reglas": "regla", "integradas": "integrada", "respuestas": "respuesta",
            "resueltos": "resuelto", "riesgos": "riesgo", "aceptados": "aceptado", "rondas": "ronda", "rutas": "ruta",
            "se solicitaron": "se solicitó", "segundos": "segundo", "tablas": "tabla", "creadas": "creada",
            "tareas": "tarea", "tipos": "tipo", "desactivados": "desactivado", "tokens": "token", "veces": "vez",
            "versiones": "versión", "útiles": "útil", "seguidos": "seguido",
            "encontraron problemas": "encontró problemas", "de ellas tienen problemas": "de ellas tiene problemas",
            "análisis": "análisis", "análisis usaron": "análisis usó",
            "sin cambios, no se volvieron": "sin cambios, no se volvió",
            "sin cambios no se volvieron": "sin cambios no se volvió",
            "sin cambios reutilizaron": "sin cambios reutilizó",
            "dan resultados distintos cada vez y no se comparan": "da resultados distintos cada vez y no se compara",
            "superaron el límite de tiempo y quedan": "superó el límite de tiempo y queda",
            "también tienen": "también tiene", "paquetes de corrección exportados": "paquete de corrección exportado",
            "más no cambiaron en sí, pero importan archivos": "más no cambió en sí, pero importa archivos"
        }
    },
    "pt_BR": {
        "words": {
            "achados": "achado", "atrasados": "atrasado", "importados": "importado", "não marcados": "não marcado",
            "arquivos": "arquivo", "adicionados": "adicionado", "antigos": "antigo", "correspondem": "corresponde",
            "dependem": "depende", "desenhados": "desenhado", "diferem": "difere",
            "foram modificados": "foi modificado", "inalterados": "inalterado", "reutilizaram": "reutilizou",
            "inalterados, não enviados": "inalterado, não enviado", "removidos": "removido", "botões": "botão",
            "bugs": "bug", "não detectados geraram": "não detectado gerou", "candidatos": "candidato", "casos": "caso",
            "problemáticos": "problemático", "seguros": "seguro", "chaves estrangeiras": "chave estrangeira",
            "colunas": "coluna", "conjuntos": "conjunto", "dão": "dá", "excederam": "excedeu",
            "foram reexecutados": "foi reexecutado", "células": "célula", "estão": "está",
            "são dependências circulares": "é uma dependência circular", "das quais passam": "das quais passa",
            "das quais têm": "das quais tem", "dependências": "dependência", "adicionadas": "adicionada",
            "dias": "dia", "úteis": "útil", "encontraram": "encontrou", "entradas": "entrada", "erradas": "errada",
            "falharam": "falhou", "falsos positivos": "falso positivo", "ferramentas": "ferramenta",
            "foram solicitados": "foi solicitado", "funções": "função", "funções e classes": "função ou classe",
            "executadas": "executada", "foram de fato executadas": "foi de fato executada",
            "leem ou gravam": "lê ou grava", "o leem ou gravam": "o lê ou grava",
            "podem ser testadas": "pode ser testada", "públicas": "pública", "têm": "tem", "horas": "hora",
            "itens": "item", "requerem": "requer", "relacionados": "relacionado", "ligações": "ligação",
            "linhas": "linha", "alteradas": "alterada", "afetam": "afeta", "inalteradas": "inalterada",
            "não enviadas": "não enviada", "não exibidas": "não exibida", "locais": "local",
            "semelhantes": "semelhante", "lotes": "lote", "minutos": "minuto", "métodos": "método",
            "módulos": "módulo", "nunca foram executadas": "nunca foi executada", "não rodaram": "não rodou",
            "não se aplicam": "não se aplica", "não são desenhados": "não é desenhado",
            "não vão rodar": "não vai rodar", "pacotes": "pacote", "exportados": "exportado", "pegos": "pego",
            "pontos": "ponto", "problemas": "problema", "atribuídos": "atribuído", "confirmados": "confirmado",
            "não resolvidos": "não resolvido", "críticos": "crítico", "estão sem solução": "está sem solução",
            "novos": "novo", "pendentes encontrados": "pendente encontrado",
            "relatados como corrigidos": "relatado como corrigido",
            "propostos mas não adotados": "proposto mas não adotado", "registros": "registro", "regras": "regra",
            "integradas": "integrada", "resolvidos": "resolvido", "respostas": "resposta", "riscos": "risco",
            "aceitos": "aceito", "rodadas": "rodada", "rotas": "rota", "segundos": "segundo", "tabelas": "tabela",
            "criadas": "criada", "tarefas": "tarefa", "tipos": "tipo", "desligados": "desligado", "tokens": "token",
            "varreduras": "varredura", "seguidas": "seguida", "usaram": "usou", "verificações": "verificação",
            "aplicáveis": "aplicável", "versões": "versão", "vezes": "vez",
            "encontraram problemas": "encontrou problemas", "das quais têm problemas": "das quais tem problemas",
            "arquivos com poucas dependências não são desenhados": "arquivo com poucas dependências não é desenhado",
            "arquivos com pouco acesso a dados não são desenhados": "arquivo com pouco acesso a dados não é desenhado",
            "dão resultados diferentes a cada vez e não são comparados": "dá resultados diferentes a cada vez e não é comparado",
            "excederam o limite de tempo e ficaram": "excedeu o limite de tempo e ficou", "também têm": "também tem",
            "pacotes de correção exportados": "pacote de correção exportado",
            "não foram alterados em si, mas importam arquivos": "não foi alterado em si, mas importa arquivos"
        }
    }
};

var letters = "0-9A-Za-z\\u00C0-\\u024F";

function escape(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// 每種語言的兩個正規表示式:整串(數字後面連著的表裡的詞)與一段一段(把整串裡的每一段換掉)
var compiled = {};

function patterns(language) {
    if (compiled[language] !== undefined)
        return compiled[language];
    var table = tables[language];
    if (!table) {
        compiled[language] = null;
        return null;
    }
    var keys = Object.keys(table.words).sort(function(a, b) { return b.length - a.length }).map(escape).join("|");
    var end = "(?![" + letters + "'’\\-])";
    compiled[language] = {
        "run": new RegExp("(^|[^" + letters + ".,/\\-])(" + (table.zero ? "[01]" : "1") + ")((?:\\s(?:" + keys + ")" + end + ")+)", "g"),
        "each": new RegExp("\\s(" + keys + ")" + end, "g"),
        "words": table.words
    };
    return compiled[language];
}

// 數字 1(法文還有 0)後面的複數換成單數;沒有表的語言原樣
function singular(text, language) {
    var p = patterns(language);
    if (!p || !text)
        return text;
    return String(text).replace(p.run, function(all, before, number, run) {
        return before + number + run.replace(p.each, function(part, words) { return " " + p.words[words] });
    });
}
