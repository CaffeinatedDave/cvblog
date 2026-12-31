---
title: "Letter Loom"
summary: "Word Games"
kicker: "Games"
weight: 10
styles:
  - "projects/letterloom/letterloom.css"
scripts:
  - "projects/letterloom/letterloom.js"
---

<div class="letterloom">
 {{< letterloom-config >}}
 <div class="daily-meta" id="dailyMeta" hidden>
   <p class="minor" id="dailyDate"></p>
   <button class="footer-link" id="historyBtn" type="button">Yesterday’s score</button>
 </div>
 <div id="playScreen">
 <div class="game-layout" id="gameLayout">
 <section class="game" id="playBoard" aria-label="Word game">
   <div class="game-head"><span class="eyebrow">Your word</span><div class="score" aria-live="polite"><span class="eyebrow">Score</span><strong id="score">0</strong><span class="score-unit">pts</span></div></div>
   <div class="slots" id="slots" aria-label="Your word, drop letters here"></div>
   <span class="word-status" id="wordStatus" role="status"></span>
   <div class="rack-head"><span class="eyebrow">Your tiles</span></div>
   <div class="rack" id="rack" aria-label="Available letters"></div>
   <div class="controls"><button class="secondary" id="shuffle" type="button"><span aria-hidden="true">⤨</span> Shuffle</button><button class="secondary" id="clear" type="button"><span aria-hidden="true">↺</span> Clear</button></div>
   <div class="board-footer">
     <div class="rack-share" id="rackShare" hidden>
       <a id="shareLink">Share this rack</a>
       <button id="copyShareLink" class="secondary" type="button">Copy link</button>
       <span id="shareStatus" class="minor" role="status"></span>
     </div>
     <button class="quiet" id="rulesBtn" type="button" hidden>How to play</button>
   </div>
 </section>
 <aside class="hunt-panel" aria-labelledby="hunt-title">
   <div class="hunt-top"><h2 id="hunt-title">Words found</h2><span id="foundRatio" class="hunt-ratio" aria-live="polite">0</span></div>
   <div class="hunt-best"><span>Best score</span><strong id="huntBest">—</strong></div>
   <div class="found-head"><span>Word</span><span>Points</span></div>
   <div class="found-scroll" id="foundScroll"><p class="found-empty" id="foundEmpty">Words you find will appear here automatically.</p><ul id="foundList" class="found-list" aria-label="Found words, highest score first"></ul></div>
   <button class="secondary finish-round" id="endRound" type="button" disabled>Finish round</button>
 </aside>
 </div>
 <div class="below" id="loadingPanel">
   <div class="minor" id="loadStatus" role="status">Loading word list…</div>
   <button class="secondary" type="button" id="retryDaily" hidden>Retry daily rack</button>
 </div>
 </div>
 <section id="result" class="game result final-result" hidden aria-labelledby="result-title">
   <div class="result-heading"><h2 id="result-title" tabindex="-1">Round complete</h2><button class="primary" id="reload" type="button">New letters</button></div>
   <div id="resultContent"></div>
   <section class="scoreboard" id="scoreboard" aria-labelledby="scoreboardTitle" hidden>
     <h3 id="scoreboardTitle">Daily leaderboard</h3>
     <p id="scoreStatus" class="minor" role="status"></p>
     <button id="retryScore" class="secondary" type="button" hidden>Retry saving score</button>
     <div class="scoreboard-table" id="leaderboard" hidden>
       <p class="minor" id="leaderboardTotal"></p>
       <table>
         <thead><tr><th scope="col">Rank</th><th scope="col">Player</th><th scope="col">Best score</th><th scope="col">Words found</th></tr></thead>
         <tbody id="leaderboardRows"></tbody>
       </table>
     </div>
   </section>
 </section>
<footer class="game-footer">
  <nav class="loom-modes" aria-label="Letter Loom modes">
    <a id="dailyMode" href="?">Daily</a>
    <a id="practiceMode" href="?mode=practice">Practice</a>
  </nav>
  <button class="footer-link" id="creditsBtn" type="button">Word list &amp; credits</button>
</footer>
<dialog id="history" aria-labelledby="historyTitle">
  <div class="dialog-top"><h2 id="historyTitle">Daily leaderboards</h2><button class="close" aria-label="Close">×</button></div>
  <div class="history-controls">
    <button class="secondary" id="historyPrevious" type="button">Previous day</button>
    <p id="historyDate"></p>
    <button class="secondary" id="historyNext" type="button">Next day</button>
  </div>
  <p class="minor" id="historyStatus" role="status"></p>
  <div class="scoreboard-table history-table" id="historyTable" hidden>
    <table>
      <thead><tr><th scope="col">Rank</th><th scope="col">Player</th><th scope="col">Best score</th><th scope="col">Words found</th></tr></thead>
      <tbody id="historyRows"></tbody>
    </table>
  </div>
</dialog>
<dialog id="rules"><div class="dialog-top"><h2>How to play</h2><button class="close" aria-label="Close">×</button></div><ol><li>Start with a shuffled rack.</li><li>Drag or tap tiles to build a word. Drag them to reorder, or tap a placed tile to return it. You can also type letters and use Backspace.</li><li>Each tile has a point value. DL doubles the letter on that slot; TL triples it. Words start at position one, so the order of letters matters. Words must contain at least two letters and appear in our word list.</li><li>Valid words are added to your list automatically. Keep adding, removing or rearranging tiles to discover more words, or use Clear to return all tiles to the rack. Each word counts once.</li></ol><p id="roundRules">Keep finding words until you are done. Finish round reveals your best score percentile (including ties), the percentage of words you found, the best available word and the score distribution. Finding every possible word finishes the round automatically. You can start with new letters after finishing.</p><button class="primary dismiss">Got it</button></dialog>
<dialog id="credits"><div class="dialog-top"><h2>Word list &amp; credits</h2><button class="close" aria-label="Close">×</button></div><p>Letter Loom uses the ENABLE (Enhanced North American Benchmark Lexicon) public-domain word list, credited to M. Cooper, Alan Beale and contributors.</p><p>We include entries of 2–10 ASCII letters. ENABLE is primarily North American English and includes some obscure and potentially offensive words.</p><p><a href="https://github.com/dolph/dictionary/blob/master/enable1.txt" target="_blank" rel="noopener">Word list source</a> · <a href="https://docs.oracle.com/cloud/latest/big-data-discovery-cloud/BDDLG/cl_aspell_english_word_list.htm" target="_blank" rel="noopener">Public-domain notice</a></p><p>Letter Loom is an independent word game, with original tile weights and visual design.</p><button class="primary dismiss">Close</button></dialog>
<!--
ENABLE (Enhanced North American Benchmark Lexicon)
Originators: M. Cooper, Alan Beale and contributors.
The ENABLE master word list was formally released into the public domain by its authors. Their notice permits use and redistribution for any purpose, and requests acknowledgment.
Source: https://github.com/dolph/dictionary/blob/master/enable1.txt
Original release documentation: https://github.com/BartMassey/wordlists/blob/main/README-enable2k.txt
Public-domain declaration: https://docs.oracle.com/cloud/latest/big-data-discovery-cloud/BDDLG/cl_aspell_english_word_list.htm
Local changes: converted to uppercase, removed entries outside 2–10 ASCII letters, sorted and deduplicated. The word list remains public domain; no exclusive rights are claimed over it.
-->
</div>
