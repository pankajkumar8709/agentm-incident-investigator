import { useEffect, useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { HealthStatus, TopologyEdge } from '../types/contracts';
import { bezier, controlPoint, type Vec3 } from './layout';

const SEGMENTS = 18;
const PER_EDGE = 16;
/** Hard cap on animated parcels so the scene holds 60fps on laptop GPUs. */
export const MAX_PARCELS = 420;

interface RoutesProps {
  edges: TopologyEdge[];
  layout: Record<string, Vec3>;
  health: Record<string, HealthStatus>;
}

const PURPLE = new THREE.Color('#b78cff').multiplyScalar(1.8);
const ORANGE = new THREE.Color('#ff8a3d').multiplyScalar(2.0);
const RED = new THREE.Color('#ff3b5c').multiplyScalar(2.2);

export function Routes({ edges, layout, health }: RoutesProps) {
  const dataEdges = useMemo(() => edges.filter((e) => e.kind === 'data' && layout[e.from] && layout[e.to]), [edges, layout]);
  const depEdges = useMemo(() => edges.filter((e) => e.kind === 'dependency' && layout[e.from] && layout[e.to]), [edges, layout]);

  const curves = useMemo(
    () =>
      dataEdges.map((e) => {
        const a = layout[e.from];
        const b = layout[e.to];
        return { a, b, c: controlPoint(a, b) };
      }),
    [dataEdges, layout],
  );

  // ---- static route lines (vertex colored; recolored when health changes) ----
  const lineGeom = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const pts = new Float32Array(dataEdges.length * SEGMENTS * 2 * 3);
    const tmp: Vec3 = [0, 0, 0];
    let o = 0;
    curves.forEach(({ a, b, c }) => {
      for (let s = 0; s < SEGMENTS; s++) {
        for (const k of [s, s + 1]) {
          bezier(a, c, b, k / SEGMENTS, tmp);
          pts[o++] = tmp[0];
          pts[o++] = tmp[1];
          pts[o++] = tmp[2];
        }
      }
    });
    g.setAttribute('position', new THREE.BufferAttribute(pts, 3));
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(pts.length), 3));
    return g;
  }, [curves, dataEdges.length]);

  const depGeom = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const pts: number[] = [];
    depEdges.forEach((e) => {
      const a = layout[e.from];
      const b = layout[e.to];
      pts.push(a[0], a[1] + 0.1, a[2], b[0], b[1] + 0.1, b[2]);
    });
    g.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    return g;
  }, [depEdges, layout]);
  const depObj = useMemo(() => {
    const line = new THREE.LineSegments(
      depGeom,
      new THREE.LineDashedMaterial({ color: '#4d148c', dashSize: 0.3, gapSize: 0.25, transparent: true, opacity: 0.7 }),
    );
    line.computeLineDistances();
    return line;
  }, [depGeom]);

  useEffect(
    () => () => {
      lineGeom.dispose();
      depGeom.dispose();
      (depObj.material as THREE.Material).dispose();
    },
    [lineGeom, depGeom, depObj],
  );

  // ---- parcels ----
  const perEdge = Math.max(2, Math.min(PER_EDGE, Math.floor(MAX_PARCELS / Math.max(1, dataEdges.length))));
  const count = dataEdges.length * perEdge;
  const mesh = useRef<THREE.InstancedMesh>(null);
  const jam = useRef<Float32Array>(new Float32Array(0));
  const starve = useRef<Float32Array>(new Float32Array(0));
  const progress = useMemo(() => {
    const p = new Float32Array(count);
    for (let i = 0; i < count; i++) p[i] = (i % perEdge) / perEdge + Math.random() * 0.02;
    return p;
  }, [count, perEdge]);
  const speeds = useMemo(() => {
    const s = new Float32Array(count);
    for (let i = 0; i < count; i++) s[i] = 0.1 + Math.random() * 0.05;
    return s;
  }, [count]);
  const parcelGeom = useMemo(() => new THREE.BoxGeometry(0.2, 0.2, 0.2), []);
  const parcelMat = useMemo(() => new THREE.MeshBasicMaterial({ toneMapped: false }), []);
  useEffect(
    () => () => {
      parcelGeom.dispose();
      parcelMat.dispose();
    },
    [parcelGeom, parcelMat],
  );

  // recolor lines on health change
  useEffect(() => {
    const attr = lineGeom.getAttribute('color') as THREE.BufferAttribute;
    const col = new THREE.Color();
    dataEdges.forEach((e, i) => {
      const bad = health[e.to] === 'failing' || health[e.from] === 'failing';
      const warn = health[e.to] === 'degraded' || health[e.from] === 'degraded';
      col.set(bad ? '#ff3b5c' : warn ? '#ffb020' : '#6a22d6');
      col.multiplyScalar(bad ? 1.4 : 0.9);
      for (let k = 0; k < SEGMENTS * 2; k++) attr.setXYZ(i * SEGMENTS * 2 + k, col.r, col.g, col.b);
    });
    attr.needsUpdate = true;
  }, [health, dataEdges, lineGeom]);

  const dummy = useMemo(() => new THREE.Object3D(), []);
  const tmp = useMemo<Vec3>(() => [0, 0, 0], []);
  const color = useMemo(() => new THREE.Color(), []);

  useFrame((_, dtRaw) => {
    const m = mesh.current;
    if (!m || count === 0) return;
    const dt = Math.min(dtRaw, 0.05);
    if (jam.current.length !== dataEdges.length) {
      jam.current = new Float32Array(dataEdges.length);
      starve.current = new Float32Array(dataEdges.length);
    }
    // Smooth per-edge jam (target failing) and starvation (source failing).
    dataEdges.forEach((e, i) => {
      const jt = health[e.to] === 'failing' ? 1 : health[e.to] === 'degraded' ? 0.45 : 0;
      const st = health[e.from] === 'failing' ? 1 : 0;
      jam.current[i] += (jt - jam.current[i]) * Math.min(1, dt * 2.5);
      starve.current[i] += (st - starve.current[i]) * Math.min(1, dt * 2.5);
    });
    for (let i = 0; i < count; i++) {
      const ei = Math.floor(i / perEdge);
      const { a, b, c } = curves[ei];
      const J = jam.current[ei];
      const S = starve.current[ei];
      let u = progress[i] + speeds[i] * dt * (1 - 0.85 * J) * (1 - 0.9 * S);
      if (u >= 1) u -= 1;
      progress[i] = u;
      // jam: parcels pile up toward the destination end of the route
      const s = u * (1 - 0.55 * J) + 0.55 * J * u * u;
      const sPos = J > 0.01 ? Math.min(1, 0.45 * J + s * (1 - 0.45 * J)) : s;
      bezier(a, c, b, sPos, tmp);
      const wobble = J > 0.3 ? Math.sin(i * 12.9 + u * 20) * 0.08 * J : 0;
      dummy.position.set(tmp[0] + wobble, tmp[1] + 0.12, tmp[2] + wobble);
      const edgeFade = Math.sin(Math.PI * Math.min(1, Math.max(0, u))) * (1 - S);
      dummy.scale.setScalar(0.5 + 0.9 * edgeFade + J * 0.3);
      dummy.rotation.set(u * 6, u * 4, 0);
      dummy.updateMatrix();
      m.setMatrixAt(i, dummy.matrix);
      color.copy(i % 3 === 0 ? ORANGE : PURPLE).lerp(RED, J);
      m.setColorAt(i, color);
    }
    m.instanceMatrix.needsUpdate = true;
    if (m.instanceColor) m.instanceColor.needsUpdate = true;
  });

  return (
    <group>
      <lineSegments geometry={lineGeom}>
        <lineBasicMaterial vertexColors transparent opacity={0.85} toneMapped={false} />
      </lineSegments>
      <primitive object={depObj} />
      {count > 0 && <instancedMesh ref={mesh} args={[parcelGeom, parcelMat, count]} frustumCulled={false} />}
    </group>
  );
}
