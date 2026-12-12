const statusNode = document.getElementById('status');
const player = document.getElementById('player');
let cursor = 0;
let previewCursor = 0;
let pending = [];
let polling = false;
let playing = false;
let finishCurrentPlayback = null;

async function getJson(url) {
  const response = await fetch(url, { cache: 'no-store' });
  if (!response.ok) throw new Error(`本地语音服务返回 ${response.status}`);
  return response.json();
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    const [data, previews] = await Promise.all([
      getJson(`/api/output/audio?after_id=${cursor}`),
      getJson(`/api/output/previews?after_id=${previewCursor}`),
    ]);
    cursor = Math.max(cursor, data.next_after_id);
    previewCursor = Math.max(previewCursor, previews.next_after_id);
    if (!data.accepting || !previews.accepting) {
      pending = [];
      player.pause();
      player.removeAttribute('src');
      player.load();
      finishCurrentPlayback?.();
      finishCurrentPlayback = null;
      playing = false;
    }
    pending.push(...data.items, ...previews.items);
    statusNode.textContent = data.accepting ? (playing ? '正在播放新生成的语音' : pending.length ? '语音已排队，准备播放' : '等待新生成的语音…') : '会话未运行或已暂停，语音输出已静音';
    playNext();
  } catch (error) {
    statusNode.textContent = `本地语音队列不可用：${error.message}`;
  } finally {
    polling = false;
  }
}

async function playNext() {
  if (playing || !pending.length) return;
  playing = true;
  const item = pending.shift();
  player.src = item.audio_url;
  let finishPlayback = null;
  try {
    const ended = new Promise((resolve, reject) => {
      finishPlayback = resolve;
      player.addEventListener('ended', resolve, { once: true });
      player.addEventListener('error', () => reject(new Error('语音文件无法播放')), { once: true });
    });
    finishCurrentPlayback = finishPlayback;
    await player.play();
    await ended;
  } catch (error) {
    statusNode.textContent = `语音播放失败：${error.message}`;
    pending.unshift(item);
    await new Promise(resolve => setTimeout(resolve, 1500));
  } finally {
    if (finishCurrentPlayback === finishPlayback) finishCurrentPlayback = null;
    playing = false;
    playNext();
  }
}

async function initialize() {
  try {
    const data = await getJson('/api/output/cursor');
    cursor = data.after_id;
    previewCursor = data.preview_after_id || 0;
    await poll();
    setInterval(poll, 500);
  } catch (error) {
    statusNode.textContent = `本地语音队列不可用：${error.message}`;
    setTimeout(initialize, 2000);
  }
}

initialize();
