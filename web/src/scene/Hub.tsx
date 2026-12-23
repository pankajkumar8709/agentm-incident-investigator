import { memo, useMemo, useRef } from 'react';
import { Html } from '@react-three/drei';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { HealthStatus, TopologyNode } from '../types/contracts';
import type { Vec3 } from './layout';
import { STATUS_HEX } from './theme';

export interface Geoms {
  source: THREE.BufferGeometry;
  ingest: THREE.BufferGeometry;
  hub: THREE.BufferGeometry;
  mart: THREE.BufferGeometry;
  cloud: THREE.BufferGeometry;
  ring: THREE.BufferGeometry;
  ripple: THREE.BufferGeometry;
  marker: THREE.BufferGeometry;
}

export function createGeoms(): Geoms {
  return {
    source: new THREE.CylinderGeometry(0.6, 0.85, 0.55, 6),
    ingest: new THREE.BoxGeometry(1.1, 0.5, 1.1),
    hub: new THREE.CylinderGeometry(0.95, 1.05, 0.42, 8),
    mart: new THREE.OctahedronGeometry(0.8, 0),
    cloud: new THREE.IcosahedronGeometry(0.6, 0),
    ring: new THREE.TorusGeometry(1.15, 0.045, 8, 48),
    ripple: new THREE.RingGeometry(0.95, 1.0, 64),
    marker: new THREE.TorusGeometry(0.42, 0.04, 8, 24),
  };
}

export function disposeGeoms(g: Geoms) {
  Object.values(g).forEach((x) => x.dispose());
}

function bodyGeom(layer: TopologyNode['layer'], g: Geoms) {
  switch (layer) {
    case 'source':
    case 'api':
      return g.source;
    case 'ingest':
      return g.ingest;
    case 'mart':
      return g.mart;
    case 'cloud':
      return g.cloud;
    default:
      return g.hub;
  }
}

const tmpColor = new THREE.Color();

interface HubProps {
  node: TopologyNode;
  pos: Vec3;
  status: HealthStatus;
  geoms: Geoms;
  selected: boolean;
  scanned: boolean;
  markerCount: number;
  phase: number;
  compact: boolean;
  onSelect?: (id: string | null) => void;
}

function HubImpl({ node, pos, status, geoms, selected, scanned, markerCount, phase, compact, onSelect }: HubProps) {
  const body = useRef<THREE.Mesh>(null);
  const ring = useRef<THREE.Mesh>(null);
  const rip1 = useRef<THREE.Mesh>(null);
  const rip2 = useRef<THREE.Mesh>(null);
  const marker = useRef<THREE.Mesh>(null);
  const hovered = useRef(false);
  const target = useMemo(() => new THREE.Color(STATUS_HEX[status]), [status]);
  const geom = bodyGeom(node.layer, geoms);
  const floating = node.layer === 'mart' || node.layer === 'cloud';

  useFrame((s, dt) => {
    const t = s.clock.elapsedTime + phase;
    const mat = body.current?.material as THREE.MeshStandardMaterial | undefined;
    const rmat = ring.current?.material as THREE.MeshBasicMaterial | undefined;
    let pulse = 0.9 + 0.15 * Math.sin(t * 1.6);
    if (status === 'degraded') pulse = 1.1 + 0.5 * Math.sin(t * 3.2);
    if (status === 'failing') pulse = Math.sin(t * 9) > 0 ? 2.4 : 0.6;
    if (hovered.current || selected || scanned) pulse += 0.5;
    if (mat) {
      mat.emissive.lerp(target, Math.min(1, dt * 6));
      mat.emissiveIntensity = pulse * 0.9;
    }
    if (rmat) {
      tmpColor.copy(target).multiplyScalar(1.6 * pulse);
      rmat.color.lerp(tmpColor, Math.min(1, dt * 6));
    }
    if (body.current) {
      body.current.rotation.y += dt * (floating ? 0.7 : 0.15);
      if (floating) body.current.position.y = 0.4 + Math.sin(t * 1.3) * 0.12;
      const k = status === 'failing' ? 1 + 0.06 * Math.sin(t * 9) : 1;
      body.current.scale.setScalar(k);
    }
    if (ring.current) ring.current.rotation.z += dt * 0.4;
    for (const [i, r] of [rip1.current, rip2.current].entries()) {
      if (!r) continue;
      const m = r.material as THREE.MeshBasicMaterial;
      if (status === 'healthy') {
        r.visible = false;
        continue;
      }
      r.visible = true;
      const speed = status === 'failing' ? 0.55 : 0.28;
      const ph = (s.clock.elapsedTime * speed + i * 0.5) % 1;
      r.scale.setScalar(1 + ph * (status === 'failing' ? 5.5 : 3));
      m.opacity = (1 - ph) * (status === 'failing' ? 0.7 : 0.35);
      m.color.copy(target);
    }
    if (marker.current) {
      marker.current.rotation.x += dt * 1.2;
      marker.current.rotation.y += dt * 0.8;
    }
  });

  return (
    <group position={pos}>
      <mesh
        ref={body}
        geometry={geom}
        position={[0, floating ? 0.4 : 0, 0]}
        onPointerOver={(e) => {
          e.stopPropagation();
          hovered.current = true;
          document.body.style.cursor = 'pointer';
        }}
        onPointerOut={() => {
          hovered.current = false;
          document.body.style.cursor = '';
        }}
        onClick={(e) => {
          e.stopPropagation();
          onSelect?.(selected ? null : node.id);
        }}
      >
        <meshStandardMaterial color="#1a1030" metalness={0.6} roughness={0.35} emissive={STATUS_HEX[status]} emissiveIntensity={0.8} />
      </mesh>
      <mesh ref={ring} geometry={geoms.ring} rotation={[Math.PI / 2, 0, 0]} position={[0, -0.18, 0]}>
        <meshBasicMaterial color={STATUS_HEX[status]} toneMapped={false} />
      </mesh>
      {[rip1, rip2].map((r, i) => (
        <mesh key={i} ref={r} geometry={geoms.ripple} rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.3, 0]} visible={false}>
          <meshBasicMaterial color={STATUS_HEX[status]} transparent opacity={0.5} depthWrite={false} toneMapped={false} side={THREE.DoubleSide} />
        </mesh>
      ))}
      {markerCount > 0 && (
        <mesh ref={marker} geometry={geoms.marker} position={[0, 1.55, 0]}>
          <meshBasicMaterial color="#ff8a3d" toneMapped={false} />
        </mesh>
      )}
      {!compact && (
        <Html center position={[0, -1.15, 0]} distanceFactor={11} zIndexRange={[10, 0]} style={{ pointerEvents: 'none' }}>
          <div
            className={`whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[11px] leading-none backdrop-blur-sm ${
              selected ? 'bg-purple-600/70 text-white' : 'bg-black/45 text-white/75'
            }`}
          >
            {node.label}
            {markerCount > 0 && <span className="ml-1 text-orange-400">◆{markerCount}</span>}
          </div>
        </Html>
      )}
    </group>
  );
}

export const Hub = memo(HubImpl);
