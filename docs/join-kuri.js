// Verify small slices in sequence. Keep the multi-gigabyte payload on disk.
(() => {
  const input = document.querySelector('#kuri-files');
  const save = document.querySelector('#kuri-save');
  const status = document.querySelector('#kuri-status');
  const block = 16 * 1024 * 1024;
  let download;
  function reset() {
    if (download) URL.revokeObjectURL(download);
    download = undefined;
    save.hidden = true;
    save.removeAttribute('href');
  }

  async function check(file, part, number) {
    if (!file || file.size !== part.size || part.blocks.length !== Math.ceil(file.size / block)) {
      throw new Error('Select the complete ' + part.name + ' file along with the other part.');
    }
    for (let i = 0; i < part.blocks.length; ++i) {
      status.textContent = 'Checking part ' + number + ' of 2 · ' + Math.floor(100 * i / part.blocks.length) + '%';
      const data = await file.slice(i * block, (i + 1) * block).arrayBuffer();
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
      const hex = Array.from(digest, b => b.toString(16).padStart(2, '0')).join('');
      if (hex !== part.blocks[i]) throw new Error('Part ' + number + ' failed verification. Download that part again.');
    }
  }

  input.addEventListener('change', async () => {
    reset();
    const files = Array.from(input.files);
    if (files.length !== 2) {
      status.textContent = 'Select both parts together using Ctrl or Shift.';
      return;
    }
    input.disabled = true;
    try {
      status.textContent = 'Loading the R2 checksums…';
      const response = await fetch('kuri-r2.json');
      if (!response.ok) throw new Error('Could not load the R2 checksums. Please refresh the page.');
      const parts = await response.json();
      // Match by length so downloads renamed by Windows still work.
      const ordered = parts.map(p => files.find(f => f.size === p.size));
      if (parts.length !== 2 || parts[0].size === parts[1].size) throw new Error('Invalid R2 file list.');
      for (let i = 0; i < 2; ++i) await check(ordered[i], parts[i], i + 1);
      download = URL.createObjectURL(new Blob(ordered, {type:'application/zip'}));
      save.href = download;
      save.hidden = false;
      status.textContent = 'Both parts verified. Keep them in place until the ZIP finishes saving.';
    } catch (error) {
      status.textContent = error.message + ' You can also join the parts in Windows using the release notes.';
    } finally {
      input.value = '';
      input.disabled = false;
    }
  });
})();