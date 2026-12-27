import { describe, expect, it } from 'vitest';
import page from '../../src-tauri/src/overlay.html?raw';

// The desktop panel is one self-contained page, so its helpers are read out of it.
const source = page.split('// --- text helpers')[1].split('// --- end text helpers')[0];
const { md, parseDraft, draftToText, mailtoUrl, speakable, asksForScreen } = new Function(
  `//${source}\nreturn { md, parseDraft, draftToText, mailtoUrl, speakable, asksForScreen };`,
)();

const reply = 'Here is a draft.\n\n```email\nTo: boss@example.com\nSubject: Out sick today\n\nHi,\n\nI am ill.\n```';

describe('panel email drafts', () => {
  it('reads the address, subject and body', () => {
    expect(parseDraft(reply)).toEqual({
      before: 'Here is a draft.',
      to: 'boss@example.com',
      subject: 'Out sick today',
      body: 'Hi,\n\nI am ill.',
      after: '',
    });
  });

  it('leaves the address empty when none was given', () => {
    expect(parseDraft('```email\nTo:\nSubject: Hi\n\nHello\n```')).toMatchObject({ to: '', subject: 'Hi', body: 'Hello' });
  });

  it('ignores ordinary answers and other code blocks', () => {
    expect(parseDraft('Paris.')).toBeNull();
    expect(parseDraft('```python\nprint(1)\n```')).toBeNull();
  });

  it('survives being edited and saved', () => {
    const draft = parseDraft(reply);
    draft.body = 'Changed';
    expect(parseDraft(draftToText(draft))).toEqual(draft);
  });

  it('keeps draft text from adding mail headers', () => {
    const url = mailtoUrl({ to: 'a@b.co?bcc=x@y.z', subject: 'A&cc=x@y.z', body: 'one\ntwo' });
    expect(url).toBe('mailto:a@b.co%3Fbcc%3Dx@y.z?subject=A%26cc%3Dx%40y.z&body=one%0D%0Atwo');
  });
});

describe('panel answers', () => {
  it('escapes markup and refuses script links', () => {
    expect(md('<img src=x onerror=alert(1)>')).not.toContain('<img');
    expect(md('[tap](javascript:alert(1))')).not.toContain('href');
    expect(md('[site](https://example.com)')).toContain('href="https://example.com"');
  });

  it('keeps list numbers', () => {
    expect(md('Answers:\n3. c\n4. d')).toBe('<p>Answers:</p><ol start="3"><li>c</li><li>d</li></ol>');
  });

  it('speaks words, not markup', () => {
    expect(speakable('**Knight** to [f6](https://example.com)')).toBe('Knight to f6');
    expect(speakable(reply)).toBe('I drafted that email. Please review it.');
  });
});

describe('panel screen requests', () => {
  it.each(['What is on my screen?', 'look at this screen', 'Can you see my screen', 'read the screen to me'])(
    'sends the screen for "%s"',
    (text) => expect(asksForScreen(text)).toBe(true),
  );

  it.each(['How do I clean my screen?', 'Best screen protector?', "Don't look at my screen", 'What time is it?'])(
    'does not send the screen for "%s"',
    (text) => expect(asksForScreen(text)).toBe(false),
  );
});
