import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Camera, Upload, Video, StopCircle, ScanSearch, CheckCircle2, AlertTriangle, RefreshCw, Cctv } from 'lucide-react';
import { api } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { resolveMediaUrl, resolveShelfImage } from '../utils/media';
import type { Shelf, ShelfInspection, Store } from '../types';
import { Badge, Button, Card, CardHeader, conditionVariant, formatDateTime, Notice, PageHeader, SafeImage } from '../components/UI';

export const ShelfMonitoringPage: React.FC = () => {
  const { t } = useLanguage();
  const [stores, setStores] = useState<Store[]>([]);
  const [shelves, setShelves] = useState<Shelf[]>([]);
  const [selectedStore, setSelectedStore] = useState<number>(0);
  const [selectedShelf, setSelectedShelf] = useState<number>(0);
  const [runOcr, setRunOcr] = useState(true);

  const [history, setHistory] = useState<ShelfInspection[]>([]);
  const [activeResult, setActiveResult] = useState<ShelfInspection | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [progressNote, setProgressNote] = useState('');
  const [error, setError] = useState('');

  // Webcam state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraOn, setCameraOn] = useState(false);

  const loadInitial = async () => {
    try {
      const [st, sh, ins] = await Promise.all([
        api.get<Store[]>('/api/stores'),
        api.get<Shelf[]>('/api/stores/shelves'),
        api.get<ShelfInspection[]>('/api/monitoring/inspections?limit=15'),
      ]);
      setStores(st);
      setShelves(sh);
      setHistory(ins);
      if (st.length > 0 && !selectedStore) setSelectedStore(st[0].id);
    } catch (e: any) {
      setError(e.message);
    }
  };

  useEffect(() => {
    loadInitial();
    return () => stopCamera();
  }, []);

  const filteredShelves = shelves.filter((s) => !selectedStore || s.store_id === selectedStore);

  const startCamera = async () => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setCameraOn(true);
    } catch (err: any) {
      setError(`Camera access denied or unavailable: ${err.message}`);
    }
  };

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOn(false);
  };

  const captureFrame = () => {
    if (!videoRef.current || !canvasRef.current) return;
    const v = videoRef.current;
    const c = canvasRef.current;
    c.width = v.videoWidth || 640;
    c.height = v.videoHeight || 480;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(v, 0, 0, c.width, c.height);
    c.toBlob((blob) => {
      if (!blob) return;
      const file = new File([blob], `webcam_${Date.now()}.jpg`, { type: 'image/jpeg' });
      setSelectedFile(file);
      setSelectedVideo(null);
      setPreviewUrl(URL.createObjectURL(blob));
      setProgressNote('Webcam frame captured. Ready to analyze.');
    }, 'image/jpeg', 0.92);
  };

  const onImagePick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setSelectedFile(f);
    setSelectedVideo(null);
    setPreviewUrl(URL.createObjectURL(f));
    setError('');
  };

  const onVideoPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setSelectedVideo(f);
    setSelectedFile(null);
    setPreviewUrl(null);
    setProgressNote(`Video selected: ${f.name} (${(f.size / (1024 * 1024)).toFixed(1)} MB)`);
    setError('');
  };

  const handleAnalyze = async () => {
    if (!selectedStore) {
      setError('Please select a store first.');
      return;
    }
    if (!selectedFile && !selectedVideo) {
      setError('Upload a shelf image, upload a video, or capture a webcam frame first.');
      return;
    }
    setError('');
    setAnalyzing(true);
    try {
      const form = new FormData();
      form.append('store_id', String(selectedStore));
      if (selectedShelf) form.append('shelf_id', String(selectedShelf));
      form.append('run_ocr', String(runOcr));

      let result: ShelfInspection;
      if (selectedVideo) {
        setProgressNote('Uploading video & sampling clearest shelf keyframe...');
        form.append('file', selectedVideo);
        result = await api.post<ShelfInspection>('/api/monitoring/analyze-video', form);
      } else {
        setProgressNote('Running object detection & empty-space analysis...');
        form.append('file', selectedFile!);
        form.append('source_type', selectedFile!.name.startsWith('webcam_') ? 'webcam' : 'image');
        result = await api.post<ShelfInspection>('/api/monitoring/analyze-image', form);
      }
      setActiveResult(result);
      setProgressNote('');
      const ins = await api.get<ShelfInspection[]>('/api/monitoring/inspections?limit=15');
      setHistory(ins);
    } catch (err: any) {
      setError(err.message || 'Analysis failed.');
      setProgressNote('');
    } finally {
      setAnalyzing(false);
    }
  };

  const openInspection = async (id: number) => {
    try {
      const detail = await api.get<ShelfInspection>(`/api/monitoring/inspections/${id}`);
      setActiveResult(detail);
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.monitoring.title')}
        subtitle="Capture, upload, and analyze shelf images or recorded videos for product visibility & gaps."
        actions={
          <Button variant="secondary" size="sm" onClick={loadInitial}>
            <RefreshCw className="w-3.5 h-3.5" /> Refresh History
          </Button>
        }
      />

      {error && <Notice variant="error" className="mb-5">{error}</Notice>}

      <Notice variant="info" className="mb-5" title="Manual Shelf Analysis (Image / Video Upload)">
        Upload a shelf photograph, video clip, or webcam capture for one-time analysis. For simulated continuous monitoring across store aisles without manual uploads, open{' '}
        <Link to="/cctv-monitoring" className="font-semibold underline inline-flex items-center gap-1">
          <Cctv className="w-3.5 h-3.5" /> CCTV Monitoring (Demo Mode)
        </Link>.
      </Notice>

      <div className="grid xl:grid-cols-3 gap-5 mb-6">
        {/* Controls Panel */}
        <Card className="xl:col-span-1">
          <CardHeader title="Inspection Input" subtitle="Select store, shelf, and capture source" />
          <div className="p-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Store</label>
              <select
                value={selectedStore}
                onChange={(e) => { setSelectedStore(Number(e.target.value)); setSelectedShelf(0); }}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-teal-500"
              >
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Shelf (Optional)</label>
              <select
                value={selectedShelf}
                onChange={(e) => setSelectedShelf(Number(e.target.value))}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-teal-500"
              >
                <option value={0}>General / Unassigned Shelf</option>
                {filteredShelves.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="flex items-center justify-center gap-2 px-3 py-2.5 rounded-lg border border-dashed border-slate-300 hover:border-teal-500 hover:bg-teal-50/40 text-xs font-medium text-slate-700 cursor-pointer transition-colors">
                <Upload className="w-4 h-4 text-teal-600" />
                Upload Image
                <input type="file" accept="image/*" onChange={onImagePick} className="hidden" />
              </label>
              <label className="flex items-center justify-center gap-2 px-3 py-2.5 rounded-lg border border-dashed border-slate-300 hover:border-sky-500 hover:bg-sky-50/40 text-xs font-medium text-slate-700 cursor-pointer transition-colors">
                <Video className="w-4 h-4 text-sky-600" />
                Upload Video
                <input type="file" accept="video/*" onChange={onVideoPick} className="hidden" />
              </label>
            </div>

            <div className="flex gap-2">
              {!cameraOn ? (
                <Button variant="secondary" size="sm" onClick={startCamera} className="flex-1">
                  <Camera className="w-4 h-4" /> Start Webcam
                </Button>
              ) : (
                <>
                  <Button size="sm" onClick={captureFrame} className="flex-1">
                    <Camera className="w-4 h-4" /> Capture Frame
                  </Button>
                  <Button variant="danger" size="sm" onClick={stopCamera}>
                    <StopCircle className="w-4 h-4" />
                  </Button>
                </>
              )}
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input type="checkbox" checked={runOcr} onChange={(e) => setRunOcr(e.target.checked)} className="rounded border-slate-300 text-teal-600" />
              Run OCR text extraction on detected crops (requires EasyOCR/Tesseract)
            </label>

            {progressNote && <p className="text-xs text-teal-700 bg-teal-50 rounded-lg px-3 py-2">{progressNote}</p>}

            <Button onClick={handleAnalyze} loading={analyzing} className="w-full py-2.5" disabled={!selectedFile && !selectedVideo}>
              <ScanSearch className="w-4 h-4" />
              {analyzing ? 'Analyzing Shelf...' : 'Analyze Shelf'}
            </Button>

            {/* Live Webcam Preview */}
            {cameraOn && (
              <div className="rounded-xl overflow-hidden border border-slate-200 bg-slate-900">
                <video ref={videoRef} autoPlay playsInline muted className="w-full h-48 object-cover" />
              </div>
            )}
            <canvas ref={canvasRef} className="hidden" />

            {previewUrl && (
              <div>
                <p className="text-[11px] font-medium text-slate-500 mb-1">Selected Image Preview</p>
                <img src={previewUrl} alt="Preview" className="w-full h-40 object-cover rounded-lg border border-slate-200" />
              </div>
            )}
          </div>
        </Card>

        {/* Results Panel */}
        <Card className="xl:col-span-2">
          <CardHeader
            title={activeResult ? `Inspection #${activeResult.id} — ${activeResult.shelf_name}` : 'Analysis Output'}
            subtitle={activeResult ? `Engine: ${activeResult.detection_engine} • OCR: ${activeResult.ocr_status_label || activeResult.ocr_engine} • Processing: ${activeResult.processing_time_ms} ms` : 'Upload or capture a shelf image and click Analyze Shelf'}
            action={activeResult && (
              <div className="flex items-center gap-2">
                {activeResult.is_demo_data && <Badge variant="purple">Seeded Demo</Badge>}
                <Badge variant={conditionVariant(activeResult.condition_status)}>{activeResult.condition_status}</Badge>
              </div>
            )}
          />
          <div className="p-5">
            {!activeResult ? (
              <div className="text-center py-16 text-slate-400">
                <ScanSearch className="w-10 h-10 mx-auto mb-2 opacity-60" />
                <p className="text-sm font-medium text-slate-600">No inspection selected</p>
                <p className="text-xs mt-1">Run a new analysis or pick a record from Recent Inspections below.</p>
              </div>
            ) : (
              <div className="space-y-5">
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                  <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-500">Detected Regions</p>
                    <p className="text-xl font-bold text-slate-900">{activeResult.total_detected}</p>
                  </div>
                  <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-500">Empty Shelf Gaps</p>
                    <p className="text-xl font-bold text-rose-600">{activeResult.empty_spaces_count}</p>
                  </div>
                  <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-500">Misplaced Flagged</p>
                    <p className="text-xl font-bold text-amber-600">{activeResult.misplaced_count}</p>
                  </div>
                  <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-500">Rack Organization</p>
                    <p className={`text-xl font-bold ${activeResult.is_unorganized ? 'text-rose-600' : 'text-emerald-600'}`}>
                      {activeResult.organization_score ?? 100}%
                    </p>
                  </div>
                  <div className="bg-slate-50 rounded-xl p-3 border border-slate-100">
                    <p className="text-[11px] text-slate-500">Visual Coverage</p>
                    <p className="text-xl font-bold text-teal-600">{Math.round((activeResult.coverage_ratio || 0) * 100)}%</p>
                  </div>
                </div>

                {/* Side by Side Original vs Analyzed */}
                <div className="grid md:grid-cols-2 gap-4">
                  <div>
                    <p className="text-xs font-semibold text-slate-600 mb-1.5">Original Image</p>
                    {activeResult.original_image_path && (
                      <SafeImage
                        src={resolveMediaUrl(activeResult.original_image_path)}
                        alt="Original shelf"
                        className="w-full h-64 object-contain bg-slate-100 rounded-xl border border-slate-200"
                        fallbackClassName="w-full h-64 rounded-xl border border-slate-200"
                      />
                    )}
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-slate-600 mb-1.5">Analyzed Image (Bounding Boxes &amp; Gaps)</p>
                    {activeResult.annotated_image_path && (
                      <SafeImage
                        src={resolveMediaUrl(activeResult.annotated_image_path)}
                        alt="Annotated shelf"
                        className="w-full h-64 object-contain bg-slate-100 rounded-xl border border-slate-200"
                        fallbackClassName="w-full h-64 rounded-xl border border-slate-200"
                      />
                    )}
                  </div>
                </div>

                {/* Structured Shelf Condition Issues */}
                {activeResult.issues && activeResult.issues.length > 0 && (
                  <div className="space-y-2.5">
                    <p className="text-xs font-semibold text-slate-900">Detected Shelf Conditions &amp; Actionable Recommendations</p>
                    <div className="grid md:grid-cols-2 gap-3">
                      {activeResult.issues.map((issue, idx) => (
                        <div key={idx} className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-slate-900">{issue.title}</span>
                            <div className="flex items-center gap-1.5 shrink-0">
                              {issue.affected_count > 0 && (
                                <Badge variant="slate">Count: {issue.affected_count}</Badge>
                              )}
                              <Badge variant={conditionVariant(issue.severity === 'Info' ? 'slate' : issue.severity)}>
                                {issue.severity}
                              </Badge>
                            </div>
                          </div>
                          <p className="text-[11px] text-slate-600 leading-relaxed">{issue.details}</p>
                          <p className="text-[11px] font-medium text-teal-700">
                            Action: {issue.recommended_action}
                          </p>
                          <p className="text-[10px] text-slate-400">Method: {issue.detection_method}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="bg-slate-50 rounded-xl p-4 border border-slate-200/80 space-y-2">
                  <p className="text-xs font-semibold text-slate-900">Summary</p>
                  <p className="text-xs text-slate-700 leading-relaxed">{activeResult.summary}</p>
                  {activeResult.recommendations?.length > 0 && (
                    <div className="pt-2">
                      <p className="text-xs font-semibold text-slate-900 mb-1">Recommendations</p>
                      <ul className="space-y-1">
                        {activeResult.recommendations.map((rec, i) => (
                          <li key={i} className="flex items-start gap-2 text-xs text-slate-700">
                            <CheckCircle2 className="w-3.5 h-3.5 text-teal-600 mt-0.5 shrink-0" />
                            <span>{rec}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>

                {activeResult.detections && activeResult.detections.length > 0 && (
                  <div className="overflow-x-auto border border-slate-200 rounded-xl">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                        <tr>
                          <th className="px-3 py-2">Label</th>
                          <th className="px-3 py-2">Category</th>
                          <th className="px-3 py-2">Zone</th>
                          <th className="px-3 py-2">Confidence</th>
                          <th className="px-3 py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {activeResult.detections.map((d) => (
                          <tr key={d.id}>
                            <td className="px-3 py-2 font-medium text-slate-900">{d.detected_label}</td>
                            <td className="px-3 py-2 text-slate-600">{d.detected_category}</td>
                            <td className="px-3 py-2 text-slate-500">{d.zone}</td>
                            <td className="px-3 py-2">{Math.round(d.confidence * 100)}%</td>
                            <td className="px-3 py-2">
                              {d.is_misplaced ? (
                                <Badge variant="amber"><AlertTriangle className="w-3 h-3 mr-1" /> Misplaced?</Badge>
                              ) : d.is_verified ? (
                                <Badge variant="emerald">Verified</Badge>
                              ) : (
                                <Badge variant="slate">Unverified</Badge>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </Card>
      </div>

      {/* Inspection History */}
      <Card>
        <CardHeader title="Recent Inspections" subtitle="Click any inspection to view full side-by-side results" />
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-100">
              <tr>
                <th className="px-4 py-3">Preview</th>
                <th className="px-4 py-3">Shelf</th>
                <th className="px-4 py-3">Source / Engine</th>
                <th className="px-4 py-3">Detected</th>
                <th className="px-4 py-3">Empty Zones</th>
                <th className="px-4 py-3">Condition</th>
                <th className="px-4 py-3">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {history.map((ins) => {
                const resolved = resolveShelfImage(ins.annotated_image_path, {
                  isDemo: ins.is_demo_data,
                  shelfName: ins.shelf_name,
                  conditionStatus: ins.condition_status,
                });
                return (
                <tr key={ins.id} onClick={() => openInspection(ins.id)} className="hover:bg-slate-50 cursor-pointer">
                  <td className="px-4 py-2.5">
                    {resolved.src && (
                      <SafeImage
                        src={resolved.src}
                        alt={ins.shelf_name}
                        className="w-20 h-12 object-cover rounded-md border border-slate-200 bg-slate-100"
                        fallbackClassName="w-20 h-12 rounded-md border border-slate-200"
                        fallbackText=""
                      />
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <p className="font-medium text-slate-900">{ins.shelf_name}</p>
                    <p className="text-[11px] text-slate-500">{ins.store_name}</p>
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="capitalize">{ins.source_type}</span> &middot; <span className="text-slate-500">{ins.detection_engine}</span>
                    {resolved.isStockDemoPhoto && <Badge variant="purple" className="ml-2">{t('common.demoPhoto')}</Badge>}
                  </td>
                  <td className="px-4 py-2.5 font-semibold">{ins.total_detected}</td>
                  <td className="px-4 py-2.5">{ins.empty_spaces_count}</td>
                  <td className="px-4 py-2.5"><Badge variant={conditionVariant(ins.condition_status)}>{ins.condition_status}</Badge></td>
                  <td className="px-4 py-2.5 text-slate-500">{formatDateTime(ins.created_at)}</td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
