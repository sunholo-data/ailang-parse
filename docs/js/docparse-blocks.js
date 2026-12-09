// Shared block helpers used by both the homepage WASM demo (wasm-demo.js)
// and the workbench (workbench.html). Anything that touches Block ADT shape
// — section unwrapping, markdown conversion, insights, merged-cell detection —
// lives here so we never again fix the same bug in two places. (See the
// "challenge_merged_cells.xlsx renders empty in workbench" regression for
// the cautionary tale.)
//
// Visual rendering (HTML) deliberately stays per-page since the homepage and
// workbench have different aesthetics. This module is the *transformation*
// layer they share, not the presentation layer.
//
// Loaded as a classic script before any consumer:
//   <script src="js/docparse-blocks.js"></script>
//
// Exposes the global `window.DocParseBlocks`.

(function () {
  'use strict';

  // ── Block type normalization ────────────────────────────────────────
  // The AILANG output_formatter emits canonical lowercase types
  // (heading, text, table, list, image, audio, video, section, change),
  // but historic output and tests sometimes used variants. Normalize here.
  function typeOf(b) {
    if (!b || typeof b !== 'object') return 'unknown';
    var t = (b.type || '').toLowerCase();
    if (t === 'heading') return 'heading';
    if (t === 'table') return 'table';
    if (t === 'change' || t === 'trackchange' || t === 'tracked') return 'change';
    if (t === 'comment') return 'comment';
    if (t === 'image') return 'image';
    if (t === 'list') return 'list';
    if (t === 'section') return 'section';
    if (t === 'text' || t === 'paragraph' || t === 'para') return 'text';
    return t || 'unknown';
  }

  // ── Cell text extraction ────────────────────────────────────────────
  // Cells can be plain strings, {text: ...} objects, or merged cells with
  // additional colSpan/rowSpan attributes.
  function cellText(c) {
    if (c == null) return '';
    if (typeof c === 'string') return c;
    if (typeof c === 'object') return c.text || '';
    return String(c);
  }

  // ── Section flattening ──────────────────────────────────────────────
  // Walks SectionBlocks recursively, returning a flat list of leaves while
  // tagging each with its enclosing section kind. Container sections (sheet,
  // article, slide, thread) get unwrapped; comment/header/footer sections
  // stay atomic because consumers usually have dedicated rendering for them.
  //
  // Returned blocks are shallow clones with a `_sectionKind` property added
  // when they originated from inside a container section. Original input is
  // never mutated.
  var ATOMIC_SECTION_KINDS = { comment: 1, header: 1, footer: 1, attachment: 1 };

  function flatten(blocks, sectionContext, sectionLabel) {
    var out = [];
    if (!Array.isArray(blocks)) return out;
    var slideCounter = 0;
    blocks.forEach(function (b) {
      if (!b || typeof b !== 'object') return;
      if (typeOf(b) === 'section' && Array.isArray(b.blocks)) {
        if (ATOMIC_SECTION_KINDS[b.kind]) {
          out.push(sectionContext ? assignTag(b, sectionContext, sectionLabel) : b);
          return;
        }
        var nextLabel = sectionLabel;
        if (b.kind === 'slide') {
          slideCounter++;
          nextLabel = b.name === 'Hidden' ? 'Slide ' + slideCounter + ' (Hidden)' : 'Slide ' + slideCounter;
        } else if (b.kind === 'notes') {
          nextLabel = b.name ? 'Notes · ' + b.name : 'Notes';
        } else if (b.name) {
          nextLabel = b.name;
        }
        flatten(b.blocks, b.kind || sectionContext, nextLabel).forEach(function (sub) { out.push(sub); });
        return;
      }
      out.push((sectionContext || sectionLabel) && !b._sectionKind ? assignTag(b, sectionContext, sectionLabel) : b);
    });
    return out;
  }

  function assignTag(block, kind, label) {
    // Shallow clone to avoid mutating parser output.
    var copy = {};
    for (var k in block) if (Object.prototype.hasOwnProperty.call(block, k)) copy[k] = block[k];
    if (kind) copy._sectionKind = kind;
    if (label) copy._sectionLabel = label;
    return copy;
  }

  // ── Merged cell detection ───────────────────────────────────────────
  function isMergedCell(c) {
    return !!(c && typeof c === 'object' && (c.colSpan > 1 || c.rowSpan > 1 || c.merged));
  }
  function isMergedTable(b) {
    if (typeOf(b) !== 'table' || !Array.isArray(b.rows)) return false;
    for (var i = 0; i < b.rows.length; i++) {
      var row = b.rows[i];
      if (!Array.isArray(row)) continue;
      for (var j = 0; j < row.length; j++) {
        if (isMergedCell(row[j])) return true;
      }
    }
    return false;
  }
  function countMergedCells(b) {
    if (typeOf(b) !== 'table' || !Array.isArray(b.rows)) return 0;
    var n = 0;
    b.rows.forEach(function (row) {
      if (!Array.isArray(row)) return;
      row.forEach(function (c) { if (isMergedCell(c)) n++; });
    });
    return n;
  }

  // ── Insights ────────────────────────────────────────────────────────
  // Counts the structural features that the homepage banner and the
  // workbench inspector both surface. Walks flattened blocks so XLSX sheet
  // sections, DOCX section wrappers, etc. all contribute correctly.
  function computeInsights(blocks) {
    var changes = 0, comments = 0, headfoot = 0, merged = 0, tables = 0, headings = 0;
    flatten(blocks).forEach(function (b) {
      var t = typeOf(b);
      if (t === 'change') changes++;
      if (t === 'comment' || b.kind === 'comment') comments++;
      if (b.kind === 'header' || b.kind === 'footer') headfoot++;
      if (t === 'table') {
        tables++;
        merged += countMergedCells(b);
      }
      if (t === 'heading') headings++;
    });
    return {
      changes: changes,
      comments: comments,
      headfoot: headfoot,
      merged: merged,
      tables: tables,
      headings: headings
    };
  }

  // ── Markdown conversion ─────────────────────────────────────────────
  // Preserves slide/sheet/chapter divisions, speaker-note labels, inline
  // formatting runs (bold, italic, strike, code, hyperlinks), and escapes
  // pipes/newlines inside table cells so PPTX/DOCX/XLSX tables stay valid.
  function toMarkdown(blocks) {
    if (!Array.isArray(blocks)) return '';
    var state = { slideNum: 0, divisionCount: 0 };
    return renderBlockListMd(blocks, state);
  }

  function renderBlockListMd(blocks, state) {
    if (!Array.isArray(blocks)) return '';
    return blocks.map(function (b) {
      if (!b || typeof b !== 'object') return '';
      if (typeOf(b) === 'section' && Array.isArray(b.blocks)) {
        return renderSectionMd(b, state);
      }
      return blockToMarkdown(b);
    }).filter(Boolean).join('\n\n');
  }

  function renderSectionMd(b, state) {
    var kind = b.kind || '';
    if (ATOMIC_SECTION_KINDS[kind] && kind === 'comment') {
      return blockToMarkdown(b);
    }
    var inner = renderBlockListMd(b.blocks, state);
    if (kind === 'slide') {
      state.slideNum++;
      state.divisionCount++;
      var isHidden = b.name === 'Hidden';
      var rule = state.divisionCount > 1 ? '---\n\n' : '';
      var firstIsHeading = b.blocks.length > 0 && typeOf(b.blocks[0]) === 'heading';
      var heading = firstIsHeading
        ? (isHidden ? '*[Hidden slide]*\n\n' : '')
        : '## Slide ' + state.slideNum + (isHidden ? ' (Hidden)' : '') + '\n\n';
      return (rule + heading + inner).trim();
    }
    if (kind === 'sheet' || kind === 'chapter') {
      state.divisionCount++;
      var sRule = state.divisionCount > 1 ? '---\n\n' : '';
      var sFirstHeading = b.blocks.length > 0 && typeOf(b.blocks[0]) === 'heading';
      var sHeading = (b.name && !sFirstHeading) ? '## ' + b.name + '\n\n' : '';
      return (sRule + sHeading + inner).trim();
    }
    if (kind === 'notes') {
      if (!inner) return '';
      var label = b.name ? '*Speaker notes (' + b.name + '):*' : '*Speaker notes:*';
      return label + '\n\n' + inner;
    }
    if (kind === 'header') return inner ? '*Header:*\n\n' + inner : '';
    if (kind === 'footer') return inner ? '*Footer:*\n\n' + inner : '';
    return inner;
  }

  function renderRunsMd(runs, fallbackText) {
    if (!Array.isArray(runs) || runs.length === 0) return fallbackText || '';
    return runs.map(function (r) {
      var t = r && r.text != null ? String(r.text) : '';
      if (!t) return '';
      if (r.code) t = '`' + t + '`';
      if (r.bold && r.italic) t = '***' + t + '***';
      else if (r.bold) t = '**' + t + '**';
      else if (r.italic) t = '*' + t + '*';
      if (r.strike) t = '~~' + t + '~~';
      if (r.href) t = '[' + t + '](' + r.href + ')';
      return t;
    }).join('');
  }

  function mdTableCell(c) {
    var raw = (c && typeof c === 'object' && Array.isArray(c.runs) && c.runs.length > 0)
      ? renderRunsMd(c.runs, cellText(c))
      : cellText(c);
    return String(raw).replace(/\|/g, '\\|').replace(/\r?\n/g, '<br>');
  }

  function blockToMarkdown(b) {
    var t = typeOf(b);
    if (t === 'heading') {
      return repeat('#', Math.max(1, Math.min(6, b.level || 1))) + ' ' + renderRunsMd(b.runs, b.text || '');
    }
    if (t === 'table') {
      var headers = (b.headers || []).map(mdTableCell);
      var rowsSrc = Array.isArray(b.rows) ? b.rows : [];
      if (headers.length === 0 && rowsSrc[0]) {
        headers = (Array.isArray(rowsSrc[0]) ? rowsSrc[0] : []).map(mdTableCell);
        rowsSrc = rowsSrc.slice(1);
      }
      if (headers.length === 0) return '';
      var sep = headers.map(function () { return '---'; });
      var dataRows = rowsSrc.map(function (r) {
        return '| ' + (Array.isArray(r) ? r : []).map(mdTableCell).join(' | ') + ' |';
      });
      return '| ' + headers.join(' | ') + ' |\n| ' + sep.join(' | ') + ' |' +
        (dataRows.length > 0 ? '\n' + dataRows.join('\n') : '');
    }
    if (t === 'list' && Array.isArray(b.items)) {
      return b.items.map(function (i, idx) {
        return (b.ordered ? (idx + 1) + '. ' : '- ') + cellText(i);
      }).join('\n');
    }
    if (t === 'change') {
      return '> **' + (b.changeType || 'change') + '** by ' + (b.author || 'unknown') + ': ' + (b.text || '');
    }
    if (t === 'comment' || b.kind === 'comment') {
      var body = b.text || extractCommentText(b);
      // Quote the annotated span so the comment and its target read as one
      // unit; an unanchored comment is labelled rather than left to imply one.
      if (b.anchored && b.anchorText) {
        return '> ' + b.anchorText + '\n>\n> **Comment (' + (b.author || 'unknown') + '):** ' + body;
      }
      if (b.anchored === false) {
        return '> **Comment (' + (b.author || 'unknown') + ', unanchored):** ' + body;
      }
      return '> **[' + (b.author || 'comment') + ']** ' + body;
    }
    if (t === 'image') {
      var imgSrc = b.title || '';
      var imgDesc = b.description || b.alt || '';
      if (imgDesc) {
        return '![' + imgDesc + '](' + imgSrc + ')';
      }
      var imgLabel = 'Embedded image' +
        (imgSrc ? ': ' + imgSrc : '') +
        (b.mime && b.mime !== 'image/unknown' ? ' (' + b.mime + ')' : '') +
        ' — add a Gemini API key in Workbench or run CLI with describe for AI visual description';
      return '![' + imgLabel + '](' + imgSrc + ')';
    }
    var txt = renderRunsMd(b.runs, b.text || '');
    if (t === 'text' && b.level > 0 && txt.trim()) {
      return repeat('  ', b.level - 1) + '- ' + txt;
    }
    return txt;
  }

  function extractCommentText(b) {
    if (!Array.isArray(b.blocks)) return '';
    return b.blocks.map(function (sub) { return sub.text || ''; }).filter(Boolean).join(' ');
  }

  function repeat(str, n) {
    var out = '';
    for (var i = 0; i < n; i++) out += str;
    return out;
  }

  // ── Public API ──────────────────────────────────────────────────────
  window.DocParseBlocks = {
    typeOf: typeOf,
    cellText: cellText,
    flatten: flatten,
    isMergedCell: isMergedCell,
    isMergedTable: isMergedTable,
    countMergedCells: countMergedCells,
    computeInsights: computeInsights,
    toMarkdown: toMarkdown,
    // Exposed for consumers that want to render a single block in their own style
    blockToMarkdown: blockToMarkdown
  };
})();
