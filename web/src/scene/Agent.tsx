import { useEffect, useMemo, useRef } from 'react';
import { Line } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { pathPoints, type Vec3 } from './layout';

const TOP = 9;

/** Scanner beam from a hovering agent drone down to the node being inspected. */
export function ScannerBeam({ target, layout }: { target?: string | null; layout: Record<string, Vec3> }) {
  const group = useRef<THREE.Group>(null);
  const beam = useRef<THREE.Mesh>(null);
  const disc = useRef<THREE.Mesh>(null);
  const drone = useRef<THREE.Mesh>(null);
  const pos = useRef(new THREE.Vector3(0, 0, 0));
  const alpha = useRef(0);
  const initialised = useRef(false);

  const beamGeom = useMemo(() => {
    // unit cone from tip (y=0.5) to base (y=-0.5), open-ended
    const g = new THREE.CylinderGeometry(0.06, 0.9, 1, 24, 1, true);
    return g;
  }, []);
  const discGeom = useMemo(() => new THREE.RingGeometry(0.55, 1.0, 48), []);
  const droneGeom = useMemo(() => new THREE.OctahedronGeometry(0.35, 0), []);
  useEffect(
    () => () => {
      beamGeom.dispose();
      discGeom.dispose();
      droneGeom.dispose();
    },
    [beamGeom, discGeom, droneGeom],
  );

  useFrame((s, dt) => {
    const p = target ? layout[target] : undefined;
    const g = group.current;
    if (!g) return;
    if (p) {
      if (!initialised.current) {
        pos.current.set(p[0], p[1], p[2]);
        initialised.current = true;
      }
      pos.current.x = THREE.MathUtils.damp(pos.current.x, p[0], 3.2, dt);
      pos.current.y = THREE.MathUtils.damp(pos.current.y, p[1], 3.2, dt);
      pos.current.z = THREE.MathUtils.damp(pos.current.z, p[2], 3.2, dt);
    }
    alpha.current = THREE.MathUtils.damp(alpha.current, p ? 1 : 0, 4, dt);
    g.visible = alpha.current > 0.02;
    g.position.copy(pos.current);
    const h = TOP - pos.current.y;
    if (beam.current) {
      beam.current.scale.set(1, h, 1);
      beam.current.position.y = h / 2;
      (beam.current.material as THREE.MeshBasicMaterial).opacity = 0.22 * alpha.current * (0.8 + 0.2 * Math.sin(s.clock.elapsedTime * 14));
    }
    if (disc.current) {
      disc.current.scale.setScalar(1 + 0.25 * Math.sin(s.clock.elapsedTime * 5));
      (disc.current.material as THREE.MeshBasicMaterial).opacity = 0.9 * alpha.current;
    }
    if (drone.current) {
      drone.current.position.y = h + Math.sin(s.clock.elapsedTime * 2) * 0.1;
      drone.current.rotation.y += dt * 2;
    }
  });

  return (
    <group ref={group} visible={false}>
      <mesh ref={beam} geometry={beamGeom} renderOrder={5}>
        <meshBasicMaterial color="#ff7a1a" transparent opacity={0.2} depthWrite={false} blending={THREE.AdditiveBlending} side={THREE.DoubleSide} toneMapped={false} />
      </mesh>
      <mesh ref={disc} geometry={discGeom} rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.28, 0]}>
        <meshBasicMaterial color="#ff8a3d" transparent opacity={0.9} depthWrite={false} blending={THREE.AdditiveBlending} toneMapped={false} side={THREE.DoubleSide} />
      </mesh>
      <mesh ref={drone} geometry={droneGeom}>
        <meshBasicMaterial color="#ffb070" toneMapped={false} />
      </mesh>
    </group>
  );
}

/** Causal chain drawn root -> alert as a glowing line that grows over ~2s whenever the chain changes. */
export function ChainPath({ chain, layout }: { chain?: string[]; layout: Record<string, Vec3> }) {
  const key = chain?.join('>') ?? '';
  const points = useMemo(() => (chain && chain.length ? pathPoints(chain, layout) : []), [chain, layout]);
  const line = useRef<{ geometry: { instanceCount: number } } | null>(null);
  const head = useRef<THREE.Mesh>(null);
  const t0 = useRef(0);
  const headGeom = useMemo(() => new THREE.SphereGeometry(0.22, 16, 16), []);
  useEffect(() => () => headGeom.dispose(), [headGeom]);

  useEffect(() => {
    t0.current = performance.now();
  }, [key]);

  useFrame(() => {
    if (!points.length) return;
    const p = Math.min(1, (performance.now() - t0.current) / 2200);
    const eased = 1 - Math.pow(1 - p, 3);
    const segs = points.length - 1;
    if (line.current) line.current.geometry.instanceCount = Math.max(1, Math.floor(eased * segs));
    if (head.current) {
      const idx = Math.min(points.length - 1, Math.floor(eased * segs));
      const pt = points[idx];
      head.current.position.set(pt[0], pt[1], pt[2]);
      head.current.scale.setScalar(p < 1 ? 1.2 : 0.01);
    }
  });

  if (points.length < 2) return null;
  return (
    <group>
      <Line
        key={key}
        ref={line as never}
        points={points}
        color="#ff6200"
        lineWidth={4.5}
        toneMapped={false}
        transparent
        opacity={0.95}
      />
      <mesh ref={head} geometry={headGeom}>
        <meshBasicMaterial color="#ffd0a0" toneMapped={false} />
      </mesh>
    </group>
  );
}
