"""Validate a paper-to-group-meeting-ppt package against its explicit page and evidence plan."""
import argparse
import json
import posixpath
import re
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

NS = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def validate(pptx, manifest, trace, preview):
    plan = json.loads(Path(manifest).read_text(encoding='utf-8'))
    errors, warnings = [], []

    def require(condition, message):
        if not condition:
            errors.append(message)

    def text(node):
        return ''.join(item.text or '' for item in node.findall('.//a:t', NS))

    def related_path(owner, target):
        return target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join(posixpath.dirname(owner), target))

    version_match = re.fullmatch(r'(\d+)\.(\d+)(?:\.(\d+))?', str(plan.get('skill_version', '2.0')))
    require(version_match is not None, 'Invalid skill version')
    version = tuple(int(part or 0) for part in version_match.groups()) if version_match else (0, 0, 0)

    def at_least(major, minor):
        return version >= (major, minor, 0)

    require(plan.get('structure_mode') in ('fixed', 'adaptive'), 'Unknown structure mode')
    pages = plan['pages']
    expected_count = plan['expected_total_slides']
    require(isinstance(expected_count, int) and expected_count > 0, 'Expected slide count must be positive')
    require(len(pages) == expected_count, 'Page plan count mismatch')
    require([page['page'] for page in pages] == list(range(1, expected_count + 1)), 'Page plan order mismatch')
    figures = plan['figures']
    figure_ids = [figure['id'] for figure in figures]
    require(len(set(figure_ids)) == len(figure_ids), 'Duplicate figure IDs')
    require(bool(figures), 'No source figures')
    if plan['structure_mode'] == 'fixed':
        require(expected_count == len(figures) + 5, 'Fixed mode requires N+5 slides')
        require([page['role'] for page in pages] == ['cover', 'outline', 'background', 'methods'] + ['result'] * len(figures) + ['limitations'], 'Fixed page roles mismatch')
        require([page.get('figure_ids') for page in pages[4:-1]] == [[figure_id] for figure_id in figure_ids], 'Fixed figure order mismatch')
    design = plan.get('design', {})
    design_basis = design.get('basis')
    require(design_basis in (None, 'standalone', 'reference'), 'Unknown visual design basis')
    if design_basis == 'standalone':
        require(bool(design.get('layout_rationale')), 'Missing standalone visual design rationale')
    if at_least(3, 1):
        require(bool(design.get('reference_pages')) or bool(design.get('layout_rationale')), 'Missing visual design basis')
        require(bool(design.get('font_roles')), 'Missing font roles')
        for page in pages:
            require(bool(page.get('layout_family')) and bool(page.get('visual_purpose')), f'Page {page["page"]}: missing visual plan')
        for asset in plan.get('contextual_assets', []):
            require(bool(asset.get('source_url')) and bool(asset.get('purpose')) and bool(asset.get('attribution')), f'Context asset {asset.get("id")}: missing source or purpose')
    check_legacy_transfers = design_basis is None and at_least(3, 4)
    if design_basis == 'reference' or check_legacy_transfers:
        transfers = design.get('reference_transfer', [])
        require(bool(transfers), 'Missing reference detail transfer records')
        for item in transfers:
            require(all(item.get(key) for key in ('reference', 'method', 'target_pages', 'observable_change')), 'Incomplete reference detail transfer record')
    if at_least(4, 2):
        require(design.get('typography_profile') in ('standalone', 'reference', 'retained', 'custom'), 'Missing resolved typography profile')
    blocks = plan['blocks']
    block_ids = [block['id'] for block in blocks]
    require(bool(blocks), 'No authored text blocks')
    require(len(set(block_ids)) == len(block_ids), 'Duplicate block IDs')
    planned_blocks = [block_id for page in pages for block_id in page.get('block_ids', [])]
    require(set(planned_blocks) == set(block_ids), 'Page/block coverage mismatch')
    if at_least(4, 2):
        require(len(planned_blocks) == len(set(planned_blocks)), 'Text block assigned to multiple pages')
        for block in blocks:
            require(any(page['page'] == block.get('page') and block['id'] in page.get('block_ids', []) for page in pages), f'{block["id"]}: block page differs from page plan')
        for page in pages:
            require(set(page.get('figure_ids', [])) <= set(figure_ids), f'Page {page["page"]}: unknown source figure ID')

    trace_text = Path(trace).read_text(encoding='utf-8')
    headings = set(re.findall(r'^##\s+(\w+)\s*$', trace_text, re.M))
    require(set(block_ids) <= headings, 'Missing trace block headings')
    require(Path(preview).is_file() and Path(preview).stat().st_size > 0, 'Missing preview')
    with zipfile.ZipFile(pptx) as package:
        require(package.testzip() is None, 'PPTX ZIP CRC failure')
        presentation = ET.fromstring(package.read('ppt/presentation.xml'))
        relationships = ET.fromstring(package.read('ppt/_rels/presentation.xml.rels'))
        targets = {item.get('Id'): item.get('Target') for item in relationships}
        slide_ids = presentation.findall('p:sldIdLst/p:sldId', NS)
        require(len(slide_ids) == expected_count, 'Actual slide count mismatch')
        size = presentation.find('p:sldSz', NS)
        width, height = int(size.get('cx')), int(size.get('cy'))
        objects_by_page, notes_by_page = [], []
        for number, slide_id in enumerate(slide_ids, 1):
            owner = related_path('ppt/presentation.xml', targets[slide_id.get('{'+NS['r']+'}id')])
            root = ET.fromstring(package.read(owner))
            objects = {}
            for tag in ('sp', 'pic', 'graphicFrame', 'cxnSp'):
                for obj in root.findall('.//p:'+tag, NS):
                    name = ''
                    props = obj.find('.//p:cNvPr', NS)
                    if props is not None:
                        name = props.get('name', '')
                        if tag == 'cxnSp' and not name:
                            name = '__unnamed_connector_'+props.get('id', '')
                        require(name not in objects, f'Page {number}: duplicate object name {name}')
                        objects[name] = obj
                    offset, extent = obj.find('.//a:xfrm/a:off', NS), obj.find('.//a:xfrm/a:ext', NS)
                    if offset is not None and extent is not None:
                        x, y = int(offset.get('x')), int(offset.get('y'))
                        w, h = int(extent.get('cx')), int(extent.get('cy'))
                        require(x >= -9144 and y >= -9144 and x+w <= width+9144 and y+h <= height+9144, f'Page {number}: object outside canvas')
                    for prop in obj.findall('.//a:rPr', NS) + obj.findall('.//a:defRPr', NS):
                        if prop.get('sz') and int(prop.get('sz')) < 1400:
                            if not name.startswith(('source-', 'page-number', 'section-label', 'cover-', 'affiliations')):
                                warnings.append(f'Page {number}: {name} has text below 14pt')
            objects_by_page.append(objects)
            rel_path = posixpath.join(posixpath.dirname(owner), '_rels', posixpath.basename(owner)+'.rels')
            notes = ''
            if rel_path in package.namelist():
                for rel in ET.fromstring(package.read(rel_path)):
                    if rel.get('Type', '').endswith('/notesSlide'):
                        notes = text(ET.fromstring(package.read(related_path(owner, rel.get('Target')))))
            notes_by_page.append(notes)
        for page in pages:
            index = page['page'] - 1
            if index >= len(objects_by_page):
                continue
            objects = objects_by_page[index]
            if page['role'] != 'cover':
                require('page-number' in objects and text(objects['page-number']).strip() == str(page['page']), f'Page {index+1}: missing/wrong page number')
                require('source-footer' in objects and bool(text(objects['source-footer']).strip()), f'Page {index+1}: missing visible source')
            for figure_id in page.get('figure_ids', []):
                prefix = 'figure:' + figure_id
                require(any((name == prefix or name.startswith(prefix+':')) and obj.tag.endswith('pic') for name, obj in objects.items()), f'Page {index+1}: missing {figure_id}')
        if at_least(3, 3):
            for page in pages:
                emphasis = page.get('emphasis', {})
                require(bool(emphasis.get('claim')), f'Page {page["page"]}: missing core claim')
                items = emphasis.get('items', [])
                if page['role'] not in ('cover', 'outline', 'backup'):
                    require(bool(items), f'Page {page["page"]}: missing authored emphasis')
                for item in items:
                    index = page['page'] - 1
                    if index >= len(objects_by_page):
                        continue
                    obj = objects_by_page[index].get(item.get('object_name'))
                    require(obj is not None, f'Page {page["page"]}: missing emphasis object {item.get("object_name")}')
                    if obj is None:
                        continue
                    require(bool(item.get('reason')), f'Page {page["page"]}: missing emphasis reason')
                    mode, phrase = item.get('mode'), item.get('phrase', '')
                    if mode != 'evidence_outline':
                        require(bool(phrase) and ''.join(phrase.split()) in ''.join(text(obj).split()), f'Page {page["page"]}: missing emphasized phrase')
                    if mode in ('red_text', 'yellow_text_on_blue'):
                        expected_color = 'C00000' if mode == 'red_text' else 'FFFF00'
                        colored = []
                        for run in obj.findall('.//a:r', NS):
                            color = run.find('a:rPr/a:solidFill/a:srgbClr', NS)
                            if color is not None and color.get('val', '').upper() == expected_color:
                                colored.append(text(run))
                        require(''.join(phrase.split()) in ''.join(''.join(colored).split()), f'Page {page["page"]}: emphasis color missing from phrase')
                    elif mode == 'yellow_fill':
                        color = obj.find('p:spPr/a:solidFill/a:srgbClr', NS)
                        filled_shape = color is not None and color.get('val', '').upper() == 'FFF2A8'
                        highlighted = []
                        for run in obj.findall('.//a:r', NS):
                            marker = run.find('a:rPr/a:highlight/a:srgbClr', NS)
                            if marker is not None and marker.get('val', '').upper() == 'FFF2A8':
                                highlighted.append(text(run))
                        filled_runs = bool(phrase) and ''.join(phrase.split()) in ''.join(''.join(highlighted).split())
                        require(filled_shape or filled_runs, f'Page {page["page"]}: editable yellow fill missing')
                    elif mode == 'evidence_outline':
                        color = obj.find('p:spPr/a:ln/a:solidFill/a:srgbClr', NS)
                        require(color is not None and color.get('val', '').upper() == 'C00000', f'Page {page["page"]}: evidence outline missing')
                        require(item.get('evidence_object') in objects_by_page[index], f'Page {page["page"]}: outline has no evidence object')
                    elif mode == 'weight':
                        weighted = [text(run) for run in obj.findall('.//a:r', NS) if run.find('a:rPr', NS) is not None and run.find('a:rPr', NS).get('b') in ('1', 'true')]
                        require(''.join(phrase.split()) in ''.join(''.join(weighted).split()), f'Page {page["page"]}: emphasized weight missing')
                    else:
                        require(False, f'Page {page["page"]}: unsupported emphasis mode {mode}')
        if at_least(3, 4):
            for page in pages:
                if page['role'] in ('cover', 'outline', 'backup'):
                    continue
                summary = page.get('corner_summary', '')
                obj = objects_by_page[page['page']-1].get('block:H'+str(page['page']))
                require(bool(summary) and obj is not None, f'Page {page["page"]}: missing right-corner conclusion')
                if obj is not None:
                    require(text(obj) == summary, f'Page {page["page"]}: corner conclusion differs from plan')
                require(not re.search(r'[？?]', summary), f'Page {page["page"]}: corner requires a formal statement')
        if at_least(3, 6):
            for page in pages:
                index = page['page']-1
                objects = objects_by_page[index]
                if page['role'] not in ('cover', 'outline', 'backup'):
                    require(bool(page.get('focus_object_names')), f'Page {page["page"]}: missing actual focus object plan')
                for name in page.get('focus_object_names', []):
                    require(name in objects, f'Page {page["page"]}: missing focus object {name}')
            for block_id in plan.get('caption_policy', {}).get('retired_display_ids', []):
                require(not any('block:'+block_id in objects for objects in objects_by_page), f'Redundant display caption returned: {block_id}')
        if at_least(3, 8):
            for page in pages:
                objects = objects_by_page[page['page']-1]
                if at_least(4, 2) and page['role'] not in ('cover', 'outline', 'backup'):
                    if page.get('conclusion_required', True):
                        require(page.get('conclusion_style') == 'blue_band_white_text', f'Page {page["page"]}: complete blue-band conclusion required')
                        require(bool(page.get('blue_conclusion_objects')), f'Page {page["page"]}: missing conclusion object mapping')
                    else:
                        require(bool(page.get('conclusion_exception_reason')), f'Page {page["page"]}: missing explicit conclusion exception basis')
                for name in page.get('blue_conclusion_objects', []):
                    obj = objects.get(name)
                    require(obj is not None, f'Page {page["page"]}: missing complete blue conclusion {name}')
                    if obj is not None:
                        colors = [x.get('val','').upper() for x in obj.findall('.//a:rPr/a:solidFill/a:srgbClr', NS)+obj.findall('.//a:defRPr/a:solidFill/a:srgbClr', NS)]
                        if page.get('conclusion_style') == 'blue_band_white_text':
                            band = objects.get('conclusion-band:'+name.removeprefix('block:'))
                            fill = band.find('p:spPr/a:solidFill/a:srgbClr', NS) if band is not None else None
                            require(fill is not None and fill.get('val','').upper() == '244C87', f'Page {page["page"]}: missing blue conclusion band')
                            require(bool(colors) and all(c == 'FFFFFF' for c in colors), f'Page {page["page"]}: conclusion band text must be white')
                            if at_least(4, 2):
                                paragraphs = [para for para in obj.findall('.//a:p', NS) if text(para).strip()]
                                require(bool(paragraphs) and all(para.find('a:pPr', NS) is not None and para.find('a:pPr', NS).get('algn') == 'ctr' for para in paragraphs), f'Page {page["page"]}: conclusion must be centered')
                                for para in paragraphs:
                                    default = para.find('a:pPr/a:defRPr', NS)
                                    for run in para.findall('a:r', NS):
                                        if not text(run).strip():
                                            continue
                                        prop = run.find('a:rPr', NS)
                                        bold = prop.get('b') if prop is not None and prop.get('b') is not None else default.get('b') if default is not None else None
                                        require(bold in ('1', 'true'), f'Page {page["page"]}: conclusion must be bold')
                                def rect(shape):
                                    off = shape.find('.//a:xfrm/a:off', NS) if shape is not None else None
                                    ext = shape.find('.//a:xfrm/a:ext', NS) if shape is not None else None
                                    return (int(off.get('x')), int(off.get('y')), int(ext.get('cx')), int(ext.get('cy'))) if off is not None and ext is not None else None
                                outer, inner = rect(band), rect(obj)
                                require(outer is not None and inner is not None, f'Page {page["page"]}: conclusion geometry missing')
                                if outer is not None and inner is not None:
                                    x, y, w, h = outer
                                    tx, ty, tw, th = inner
                                    require(tx >= x-9144 and ty >= y-9144 and tx+tw <= x+w+9144 and ty+th <= y+h+9144, f'Page {page["page"]}: conclusion text box extends outside band')

                        else:
                            require(bool(colors) and all(c in ('093F91','0070C0','0B3DA9','244C87') for c in colors), f'Page {page["page"]}: conclusion is not consistently blue')
                if page.get('conclusion_style') == 'blue_band_white_text':
                    bands = [objects.get('conclusion-band:'+name.removeprefix('block:')) for name in page.get('blue_conclusion_objects', [])]
                    band_tops = [int(obj.find('.//a:xfrm/a:off', NS).get('y')) for obj in bands if obj is not None]
                    for name, obj in objects.items():
                        if name.startswith(('conclusion-band:', 'source-', 'page-number')) or name in page.get('blue_conclusion_objects', []):
                            continue
                        off, ext = obj.find('.//a:xfrm/a:off', NS), obj.find('.//a:xfrm/a:ext', NS)
                        if off is not None and ext is not None and band_tops:
                            require(int(off.get('y'))+int(ext.get('cy')) <= min(band_tops)+9144, f'Page {page["page"]}: {name} enters reserved conclusion band')
                for name in page.get('section_objects', []):
                    require(name in objects, f'Page {page["page"]}: missing planned sectional object {name}')
                for name in page.get('shared_layer_objects', []):
                    require(name in objects, f'Page {page["page"]}: missing shared-information object {name}')
                for field in page.get('comparison_fields', []):
                    labels = [objects.get(name) for name in field.get('labels', [])]
                    require(bool(labels) and all(obj is not None for obj in labels), f'Page {page["page"]}: missing comparison field {field.get("role")}')
                    if labels and all(obj is not None for obj in labels):
                        require(all(text(obj) == field.get('role') for obj in labels), f'Page {page["page"]}: inconsistent comparison labels')
                        positions = [obj.find('.//a:xfrm/a:off', NS) for obj in labels]
                        require(all(pos is not None for pos in positions) and max(int(pos.get('y')) for pos in positions)-min(int(pos.get('y')) for pos in positions) <= 18288, f'Page {page["page"]}: comparison field baselines differ')
                    for name in field.get('content', []):
                        require(name in objects, f'Page {page["page"]}: missing comparison content {name}')
                for heading in page.get('inline_headings', []):
                    obj = objects.get(heading.get('object_name'))
                    require(obj is not None, f'Page {page["page"]}: missing inline heading object')
                    if obj is not None:
                        marked = []
                        for run in obj.findall('.//a:r', NS):
                            prop = run.find('a:rPr', NS)
                            color = prop.find('a:solidFill/a:srgbClr', NS) if prop is not None else None
                            if prop is not None and prop.get('b') in ('1','true') and color is not None and color.get('val','').upper() == '093F91':
                                marked.append(text(run))
                        require(heading.get('phrase','') in ''.join(marked), f'Page {page["page"]}: inline heading formatting missing')
                for name in page.get('native_bullet_objects', []):
                    obj = objects.get(name)
                    require(obj is not None and bool(obj.findall('.//a:buChar', NS)+obj.findall('.//a:buAutoNum', NS)), f'Page {page["page"]}: missing native list formatting {name}')
        for asset in plan.get('semantic_assets', []):
            require(bool(asset.get('source')) and bool(asset.get('purpose')), f'Semantic asset {asset.get("id")}: missing source or purpose')
            name = 'semantic:' + asset['id']
            require(any(name in objects and objects[name].tag.endswith('pic') for objects in objects_by_page), f'Missing semantic picture {name}')
        for asset in plan.get('contextual_assets', []):
            index = asset['page'] - 1
            require(0 <= index < len(objects_by_page) and 'context:'+asset['id'] in objects_by_page[index], f'Context asset {asset["id"]}: missing picture object')
        if plan.get('design', {}).get('cover_mode') in ('paper_header_screenshot', 'paper_header_screenshot_minimal'):
            cover_picture = objects_by_page[0].get('paper-cover') if objects_by_page else None
            require(cover_picture is not None and cover_picture.tag.endswith('pic'), 'Missing paper header screenshot on cover')
        if plan.get('design', {}).get('cover_mode') == 'paper_header_screenshot_minimal':
            allowed = set(plan['design'].get('cover_allowed_text_names', ['chinese-title', 'presenter', 'date']))
            actual = {name for name, obj in objects_by_page[0].items() if obj.tag.endswith('sp') and text(obj).strip()}
            require(actual == allowed, 'Cover native text must match the explicitly requested identity fields')
        for field in ('presenter', 'date'):
            require(bool(objects_by_page) and field in objects_by_page[0] and objects_by_page[0][field].tag.endswith('sp'), f'Missing native cover field {field}')
        if plan.get('notes_policy', {}).get('mode') == 'concise_supplements':
            normalized = lambda value: ''.join(value.split())
            seen_paragraphs = {}
            for page in pages:
                index = page['page'] - 1
                paragraphs = page.get('notes_paragraphs', [])
                actual = notes_by_page[index] if index < len(notes_by_page) else ''
                require(normalized(actual) == normalized('\n'.join(paragraphs)), f'Page {page["page"]}: actual notes differ from concise notes plan')
                for paragraph in paragraphs:
                    value = normalized(paragraph)
                    if len(value) >= 40:
                        require(value not in seen_paragraphs, f'Page {page["page"]}: duplicate long note paragraph from page {seen_paragraphs.get(value)}')
                        seen_paragraphs[value] = page['page']
                require(not re.search(r'(?:^|\n)(?:B|R|F|C|K|H|L)\d+\s*\n|edit_status|humanized|layout_config_version', actual), f'Page {page["page"]}: editing logs leaked into notes')
            for figure in figures:
                caption = normalized(figure.get('caption_original', ''))
                owner = figure.get('notes_owner_page')
                matches = [i+1 for i, note in enumerate(notes_by_page) if caption and caption in normalized(note)]
                require(matches == [owner], f'{figure["id"]}: caption must occur once on declared notes owner page')
        for item in plan.get('spacing_reviews', []):
            objects = objects_by_page[item['page']-1]
            def y_bounds(name):
                obj = objects.get(name)
                if obj is None:
                    return None
                off, ext = obj.find('.//a:xfrm/a:off', NS), obj.find('.//a:xfrm/a:ext', NS)
                return (int(off.get('y')) / 914400, (int(off.get('y'))+int(ext.get('cy'))) / 914400) if off is not None and ext is not None else None
            destination = y_bounds(item['to_object'])
            sources = [y_bounds(name) for name in item['from_objects']]
            require(destination is not None and all(value is not None for value in sources), f'Page {item["page"]}: spacing objects missing')
            if destination is not None and sources and all(value is not None for value in sources):
                gap = destination[0] - max(value[1] for value in sources)
                require(-0.01 <= gap <= item['max_gap_in'], f'Page {item["page"]}: semantic group gap {gap:.2f}in outside reviewed limit')
        for asset in plan.get('conceptual_assets', []):
            require(bool(asset.get('source')) and bool(asset.get('purpose')) and bool(asset.get('limitations')), 'Conceptual illustration requires provenance, purpose and scientific limits')
            objects = objects_by_page[asset['page']-1]
            require(any(name.startswith('concept:') and obj.tag.endswith('pic') for name, obj in objects.items()), f'Page {asset["page"]}: missing conceptual illustration')
            for name in asset.get('native_objects', []):
                require(name in objects and objects[name].tag.endswith('sp'), f'Page {asset["page"]}: concept label is not native/editable: {name}')
        for block in blocks:
            page = block['page']
            require(1 <= page <= len(objects_by_page), f'{block["id"]}: invalid page')
            for key in ('source', 'evidence', 'draft', 'humanized', 'final', 'edit_status', 'edit_reason'):
                require(bool(block.get(key)), f'{block["id"]}: missing {key}')
            if not 1 <= page <= len(objects_by_page):
                continue
            obj = objects_by_page[page-1].get(block.get('object_name', 'block:'+block['id']))
            require(obj is not None and obj.tag.endswith(('sp', 'graphicFrame')), f'{block["id"]}: missing native text object')
            if obj is not None:
                expected_text, actual_text = ''.join(block['final'].split()), ''.join(text(obj).split())
                if at_least(4, 2) and obj.tag.endswith('sp'):
                    require(expected_text == actual_text, f'{block["id"]}: final text mismatch')
                else:
                    require(expected_text in actual_text, f'{block["id"]}: final text mismatch')
                    if at_least(4, 2) and obj.tag.endswith('graphicFrame'):
                        warnings.append(f'{block["id"]}: table text checked by containment; target cells require separate review')
        for figure in figures:
            require(figure.get('guide_block_id') in block_ids, f'{figure["id"]}: missing Chinese guide block')
            require(figure.get('condition_block_id') in block_ids, f'{figure["id"]}: missing condition block')
            owner_pages = [page['page']-1 for page in pages if figure['id'] in page.get('figure_ids', [])]
            require(bool(owner_pages), f'{figure["id"]}: no planned owner page')
            original_caption = ''.join(figure.get('caption_original', '').split())
            require(bool(original_caption) and any(original_caption in ''.join(notes_by_page[index].split()) for index in owner_pages if index < len(notes_by_page)), f'{figure["id"]}: original caption missing from notes')
    warnings.append('Visual readability, raster labels, source fidelity and scientific claims require separate review.')
    return {'status': 'failed' if errors else 'passed', 'scope': 'structural_only', 'errors': errors, 'warnings': sorted(set(warnings))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pptx')
    for field in ('manifest', 'trace', 'preview'):
        parser.add_argument('--'+field, required=True)
    args = parser.parse_args()
    try:
        result = validate(args.pptx, args.manifest, args.trace, args.preview)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile) as exc:
        result = {'status': 'failed', 'scope': 'structural_only', 'errors': [str(exc)], 'warnings': []}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
