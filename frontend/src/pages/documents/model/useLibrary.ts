import { useEffect, useState } from 'react';
import {
  getDocumentsLibrary,
  saveDocument,
  type LibraryItem,
} from '@/shared/api';
export function useLibrary() {
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision((n) => n + 1);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      setLoading(true);
      setError('');
      const docs = new Map<string, LibraryItem>();
      for (let offset = 0; !signal.aborted; offset += 100) {
        const page = await getDocumentsLibrary({ offset, limit: 100, signal });
        const previous = docs.size;
        for (const d of page) docs.set(d.documentId, d);
        if (page.length < 100 || docs.size === previous) break;
      }
      if (!signal.aborted) setItems([...docs.values()]);
    }
    void load()
      .catch(() => {
        if (!signal.aborted)
          setError('Не удалось получить библиотеку документов.');
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [revision]);
  async function upload(file: File) {
    setUploading(true);
    setNotice('');
    setError('');
    try {
      const result = await saveDocument(file);
      setNotice(
        [file.name + ' загружен.', result.warning].filter(Boolean).join(' '),
      );
      refresh();
    } catch (e) {
      setError(
        e instanceof Error ? e.message : 'Не удалось загрузить документ.',
      );
    } finally {
      setUploading(false);
    }
  }
  return { items, error, notice, loading, uploading, upload, refresh };
}
