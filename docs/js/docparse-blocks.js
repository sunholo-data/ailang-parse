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
  //
  // opts (optional):
  //   imageMarkdown(b) — return a markdown string for an image block, or
  //     null to fall back to the default rendering. The LLM bundle uses it
  //     to point each embedded image at its extracted file in images/.
  function toMarkdown(blocks, opts) {
    if (!Array.isArray(blocks)) return '';
    var state = { slideNum: 0, divisionCount: 0, opts: opts || {} };
    return renderBlockListMd(blocks, state);
  }

  function renderBlockListMd(blocks, state) {
    if (!Array.isArray(blocks)) return '';
    return blocks.map(function (b) {
      if (!b || typeof b !== 'object') return '';
      if (typeOf(b) === 'section' && Array.isArray(b.blocks)) {
        return renderSectionMd(b, state);
      }
      if (typeOf(b) === 'image' && state.opts.imageMarkdown) {
        var custom = state.opts.imageMarkdown(b);
        if (custom != null) return custom;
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

  // ── LLM bundle ──────────────────────────────────────────────────────
  // A parsed document as something a person can drop straight into
  // ChatGPT / Claude / Gemini with no API key: Markdown whose image
  // blocks reference extracted files in images/, the images themselves,
  // and a JSON copy of the blocks with the base64 payloads replaced by
  // those same relative paths. Pure data in, plain data out — the page
  // that calls it owns the ZIP writer.

  var IMAGE_EXT = {
    'image/png': 'png', 'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/gif': 'gif',
    'image/webp': 'webp', 'image/bmp': 'bmp', 'image/svg+xml': 'svg',
    'image/tiff': 'tiff', 'image/emf': 'emf', 'image/x-emf': 'emf',
    'image/wmf': 'wmf', 'image/x-wmf': 'wmf'
  };

  // The embedded payload of an image block as clean base64, or null.
  // Accepts raw base64 in `data` (what the browser parser hydrates) and
  // `data:<mime>;base64,...` URLs in either `data` or `src` (what small
  // CLI JSON payloads carry). A data: URL's mime wins over the block's,
  // since it describes the bytes themselves.
  function imagePayload(b) {
    if (!b || typeof b !== 'object') return null;
    var raw = (typeof b.data === 'string' && b.data) ? b.data
      : (typeof b.src === 'string' && /^data:/i.test(b.src)) ? b.src : '';
    if (!raw) return null;
    var mime = b.mime && b.mime !== 'image/unknown' ? b.mime : '';
    var m = /^data:([^;,]*)((?:;[^;,]*)*),/i.exec(raw);
    if (m) {
      if (!/;base64/i.test(m[2])) return null;
      if (m[1]) mime = m[1].toLowerCase();
      raw = raw.slice(m[0].length);
    }
    var b64 = raw.replace(/\s+/g, '').replace(/-/g, '+').replace(/_/g, '/');
    if (!b64 || !/^[A-Za-z0-9+/]+=*$/.test(b64)) return null;
    var pad = b64.charAt(b64.length - 1) === '=' ? (b64.charAt(b64.length - 2) === '=' ? 2 : 1) : 0;
    return { base64: b64, mime: mime || 'application/octet-stream', bytes: Math.floor(b64.length * 3 / 4) - pad };
  }

  function slug(s) {
    return String(s || '').toLowerCase()
      .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48);
  }

  function imageExt(mime, title) {
    if (IMAGE_EXT[mime]) return IMAGE_EXT[mime];
    var m = /\.([a-z0-9]{2,5})$/i.exec(title || '');
    return m ? m[1].toLowerCase() : 'bin';
  }

  // Walks the block tree in document order and gives every distinct
  // embedded image one file under images/. Identical payloads (the same
  // logo on twelve slides) share one file. Names carry their slide or
  // sheet so a model can tie "slide-5-image1.png" back to the text.
  //
  // Returns { images: [entry], lookup(block) -> entry|null, undescribed }.
  // lookup accepts the original blocks or flatten()'s clones (it keys on
  // the payload string, which clones share).
  function indexImages(blocks) {
    var images = [];
    var byRaw = new Map();
    var byB64 = new Map();
    var usedNames = {};
    var slideNum = 0;

    function contextFor(stack) {
      for (var i = stack.length - 1; i >= 0; i--) {
        var s = stack[i];
        if (s.kind === 'slide') return { file: 'slide-' + s.num, label: 'slide ' + s.num };
        if (s.kind === 'sheet' && s.name) return { file: 'sheet-' + slug(s.name), label: 'sheet ' + s.name };
        if (s.kind === 'header' || s.kind === 'footer') return { file: s.kind, label: s.kind };
      }
      return null;
    }

    function uniqueName(base, ext) {
      var name = base + '.' + ext;
      for (var n = 2; usedNames[name]; n++) name = base + '-' + n + '.' + ext;
      usedNames[name] = true;
      return name;
    }

    function visit(list, stack) {
      if (!Array.isArray(list)) return;
      list.forEach(function (b) {
        if (!b || typeof b !== 'object') return;
        if (typeOf(b) === 'section' && Array.isArray(b.blocks)) {
          var frame = { kind: b.kind, name: b.name };
          if (b.kind === 'slide') frame.num = ++slideNum;
          visit(b.blocks, stack.concat([frame]));
          return;
        }
        if (typeOf(b) !== 'image') return;
        var rawKey = b.data || b.src;
        if (byRaw.has(rawKey)) {
          var seen = byRaw.get(rawKey);
          if (seen) {
            seen.occurrences++;
            if (b.description || b.alt) seen.described = true;
          }
          return;
        }
        var p = imagePayload(b);
        if (!p) { byRaw.set(rawKey, null); return; }
        var entry = byB64.get(p.base64);
        if (entry) {
          entry.occurrences++;
        } else {
          var ctx = contextFor(stack);
          var titleBase = slug(String(b.title || '').split('/').pop().replace(/\.[^.]+$/, ''));
          var n = images.length + 1;
          var base = titleBase || ('image-' + (n < 10 ? '0' : '') + n);
          if (ctx) base = ctx.file + '-' + base;
          var name = uniqueName(base, imageExt(p.mime, b.title));
          entry = {
            index: n,
            name: name,
            path: 'images/' + name,
            mime: p.mime,
            base64: p.base64,
            bytes: p.bytes,
            label: 'Image ' + n + (ctx ? ' (' + ctx.label + ')' : ''),
            described: !!(b.description || b.alt),
            occurrences: 1
          };
          images.push(entry);
          byB64.set(p.base64, entry);
        }
        if (b.description || b.alt) entry.described = true;
        byRaw.set(rawKey, entry);
      });
    }
    visit(blocks, []);

    return {
      images: images,
      undescribed: images.filter(function (e) { return !e.described; }).length,
      lookup: function (b) {
        if (!b || typeof b !== 'object') return null;
        var hit = byRaw.get(b.data || b.src);
        return hit || null;
      }
    };
  }

  function mdAlt(s) {
    return String(s).replace(/\s+/g, ' ').trim().replace(/([\[\]\\])/g, '\\$1');
  }

  // Markdown for one image block inside the bundle, or null when the block
  // has no embedded payload (an external URL keeps the default rendering).
  function bundleImageMarkdown(b, index) {
    var entry = index.lookup(b);
    if (!entry) return null;
    var desc = String(b.description || '').trim();
    var alt = String(b.alt || '').trim();
    // A short one-line description reads best as the alt text itself;
    // anything longer goes underneath so the link stays legible.
    if (!alt && desc && desc.length <= 200 && desc.indexOf('\n') === -1) {
      return '![' + mdAlt(desc) + '](' + entry.path + ')';
    }
    var md = '![' + mdAlt(alt || entry.label) + '](' + entry.path + ')';
    if (desc) md += '\n\n*Image description:* ' + desc.replace(/\s*\n\s*/g, ' ');
    return md;
  }

  // Deep copy of the blocks with every embedded payload replaced by its
  // relative imagePath, so the JSON is small enough to paste into a model.
  function stripImageData(blocks, index) {
    index = index || indexImages(blocks);
    function strip(v) {
      if (Array.isArray(v)) return v.map(strip);
      if (!v || typeof v !== 'object') return v;
      var out = {};
      var entry = typeOf(v) === 'image' ? index.lookup(v) : null;
      for (var k in v) {
        if (!Object.prototype.hasOwnProperty.call(v, k)) continue;
        if (entry && k === 'data') continue;
        if (entry && k === 'src' && /^data:/i.test(String(v.src))) continue;
        out[k] = strip(v[k]);
      }
      if (entry) out.imagePath = entry.path;
      return out;
    }
    return strip(blocks);
  }

  function bundleStem(filename) {
    var stem = String(filename || '').split(/[\\/]/).pop().replace(/\.[^.]+$/, '');
    stem = stem.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '_').trim();
    return stem || 'document';
  }

  // ── Document metadata ───────────────────────────────────────────────
  // The document's own properties (OOXML docProps/core.xml, app.xml and
  // custom.xml; ODF meta.xml) as doc_properties.ail reads them: original
  // qualified names, original values and timestamps, and the part and element
  // path each came from. This is where editing time and authorship live
  // (TotalTime, cp:revision, cp:lastModifiedBy, meta:editing-duration, ...).
  // Nothing here renames or converts a value; metadata.json is the record and
  // the Markdown section is a readable listing of the same thing.
  var BUNDLE_GENERATOR = 'AILANG Parse Workbench (in-browser, no upload)';

  // opts: { format, properties: [{source, path, name, value, type?}],
  //         file: { name, size, lastModified (ms since epoch) } }
  function buildDocMetadata(filename, opts) {
    opts = opts || {};
    var props = Array.isArray(opts.properties) ? opts.properties : [];
    var sources = [];
    props.forEach(function (p) {
      if (p && p.source && sources.indexOf(p.source) === -1) sources.push(p.source);
    });
    var meta = {
      filename: String(filename || ''),
      format: String(opts.format || ''),
      generator: BUNDLE_GENERATOR,
      sources: sources,
      properties: props.map(function (p) {
        var o = { source: String(p.source || ''), path: String(p.path || ''), name: String(p.name || ''), value: String(p.value == null ? '' : p.value) };
        if (p.type) o.type = String(p.type);
        return o;
      })
    };
    var f = opts.file;
    if (f && typeof f.lastModified === 'number' && isFinite(f.lastModified)) {
      meta.file = {
        name: String(f.name || filename || ''),
        bytes: typeof f.size === 'number' ? f.size : null,
        lastModified: new Date(f.lastModified).toISOString(),
        lastModifiedSource: 'file system of the computer it was opened on (browser File.lastModified), not a document property'
      };
    }
    return meta;
  }

  // An attribute-borne property (ODF meta:document-statistic, meta:template)
  // reads as element/@attribute; everything else by its own name.
  function metadataLabel(p) {
    var at = p.path.lastIndexOf('/@');
    if (at === -1) return p.name;
    var elStart = p.path.lastIndexOf('/', at - 1);
    return p.path.slice(elStart + 1);
  }

  function mdMetaCell(v) {
    return String(v).replace(/\|/g, '\\|').replace(/\r?\n/g, '<br>');
  }

  // The "Document metadata" Markdown section, or '' when the file has no
  // properties (text formats). Empty properties are named, not tabled.
  // opts.inBundle: point at metadata.json for the element paths.
  function metadataMarkdown(meta, opts) {
    var props = meta && Array.isArray(meta.properties) ? meta.properties : [];
    if (!props.length) return '';
    var shown = props.filter(function (p) { return p.value !== ''; });
    var empty = props.filter(function (p) { return p.value === ''; });
    var lines = [
      '## Document metadata',
      '',
      'Properties as recorded in the file, with their original names and values' +
        (opts && opts.inBundle ? '; metadata.json has each one\'s element path.' : '.'),
      ''
    ];
    if (shown.length) {
      lines.push('| Property | Value | Source |', '| --- | --- | --- |');
      shown.forEach(function (p) {
        lines.push('| ' + mdMetaCell(metadataLabel(p)) + ' | ' + mdMetaCell(p.value) + ' | ' + mdMetaCell(p.source) + ' |');
      });
    }
    if (empty.length) {
      if (shown.length) lines.push('');
      lines.push('Empty in the file: ' + empty.map(function (p) { return mdMetaCell(metadataLabel(p)); }).join(', ') + '.');
    }
    return lines.join('\n');
  }

  // Document Markdown followed by its metadata section (when there is one).
  function withMetadataMarkdown(markdown, meta, opts) {
    var section = metadataMarkdown(meta, opts);
    if (!section) return markdown;
    return markdown ? markdown + '\n\n' + section : section;
  }

  // Everything that goes in the ZIP, as a flat file list:
  //   { path, text }   for <stem>.md, <stem>.json, metadata.json, README.txt
  //   { path, base64 } for images/<name>
  // opts: as buildDocMetadata.
  function buildLlmBundle(blocks, filename, opts) {
    var index = indexImages(blocks);
    var stem = bundleStem(filename);
    var metadata = buildDocMetadata(filename || stem, opts);
    var markdown = withMetadataMarkdown(toMarkdown(blocks, {
      imageMarkdown: function (b) { return bundleImageMarkdown(b, index); }
    }), metadata, { inBundle: true });
    var json = {
      filename: String(filename || stem),
      generator: BUNDLE_GENERATOR,
      images: index.images.map(function (e) {
        return { path: e.path, mime: e.mime, bytes: e.bytes, described: e.described };
      }),
      blocks: stripImageData(blocks, index)
    };
    var readme = [
      stem + ' — LLM bundle from the AILANG Parse Workbench (parsed locally in your browser; nothing was uploaded).',
      'Upload ' + stem + '.md (and any files in images/) together into ChatGPT, Claude, or Gemini to analyze the complete document (text, tables, speaker notes, comments, charts, embedded workbooks, and visuals) without needing an API key.',
      index.images.length
        ? 'The Markdown references each image by its file name, e.g. ' + index.images[0].path + '; ' + index.images.length + ' image file(s) are included.'
        : 'This document has no embedded images.',
      stem + '.json holds the same content as structured blocks' + (index.images.length ? '; each image block\'s "imagePath" points into images/.' : '.'),
      metadata.properties.length
        ? 'metadata.json lists the document\'s own properties exactly as the file records them: original names, values and timestamps, with the part and element path each came from (also summarised at the end of ' + stem + '.md). ' +
          'For authorship and editing time, Office files have dc:creator, cp:lastModifiedBy, cp:revision (number of saves), dcterms:created, dcterms:modified and TotalTime in docProps/app.xml (total editing time in minutes); ' +
          'OpenDocument files have meta:initial-creator, dc:creator, meta:creation-date, dc:date, meta:editing-cycles and meta:editing-duration (an ISO 8601 duration such as PT1H30M).'
        : 'metadata.json records the file itself; this format carries no document properties.'
    ].join('\n') + '\n';
    var files = [
      { path: stem + '.md', text: markdown + '\n' },
      { path: stem + '.json', text: JSON.stringify(json, null, 2) + '\n' },
      { path: 'metadata.json', text: JSON.stringify(metadata, null, 2) + '\n' },
      { path: 'README.txt', text: readme }
    ];
    index.images.forEach(function (e) { files.push({ path: e.path, base64: e.base64 }); });
    return { stem: stem, files: files, markdown: markdown, json: json, metadata: metadata, readme: readme, images: index.images, index: index };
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
    blockToMarkdown: blockToMarkdown,
    // LLM bundle (Markdown + images/ + slim JSON) — see buildLlmBundle
    imagePayload: imagePayload,
    indexImages: indexImages,
    stripImageData: stripImageData,
    bundleStem: bundleStem,
    buildLlmBundle: buildLlmBundle,
    // Document metadata (metadata.json + the Markdown section)
    buildDocMetadata: buildDocMetadata,
    metadataMarkdown: metadataMarkdown,
    withMetadataMarkdown: withMetadataMarkdown
  };
})();
