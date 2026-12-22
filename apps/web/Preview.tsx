import React, { useEffect, useRef, useState } from "react";
import * as T from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export function Preview({ url, loaded }: { url: string; loaded: () => void }) {
  const host = useRef<HTMLDivElement>(null);
  const command = useRef((_: string) => {});
  const [message, set] = useState("加载 GLB…");
  useEffect(() => {
    const div = host.current!,
      scene = new T.Scene(),
      renderer = new T.WebGLRenderer({ antialias: true });
    const width = div.clientWidth,
      height = 420,
      ratio = width / height;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setClearColor(0x25292f);
    div.appendChild(renderer.domElement);
    scene.add(new T.HemisphereLight(0xffffff, 0xc8d2ee, 2));
    const light = new T.DirectionalLight(0xfff4eb, 2);
    light.position.set(4, 5, 3);
    scene.add(light);
    let controls: OrbitControls,
      camera: T.Camera,
      disposed = false,
      frame = 0;
    function display(ortho: boolean, v: T.Vector3) {
      controls?.dispose();
      camera = ortho
        ? new T.OrthographicCamera(
            -1.25 * ratio,
            1.25 * ratio,
            1.25,
            -1.25,
            0.01,
            100,
          )
        : new T.PerspectiveCamera(38, ratio, 0.01, 100);
      camera.position.copy(v);
      controls = new OrbitControls(camera, renderer.domElement);
      controls.target.set(0, 0.925, 0);
      controls.update();
    }
    display(false, new T.Vector3(1.7, 1.9, 3.2));
    function render() {
      controls.update();
      renderer.render(scene, camera);
      frame = requestAnimationFrame(render);
    }
    render();
    new GLTFLoader().load(
      url,
      (g) => {
        if (disposed) return;
        scene.add(g.scene);
        const box = new T.Box3().setFromObject(g.scene);
        const bounds = new T.Box3Helper(box, 0xb5e78d);
        bounds.visible = false;
        scene.add(bounds);
        const materials = new Set<T.MeshStandardMaterial>();
        let tris = 0;
        g.scene.traverse((o) => {
          if (o instanceof T.Mesh) {
            tris +=
              (o.geometry.index?.count ??
                o.geometry.attributes.position.count) / 3;
            materials.add(o.material);
          }
        });
        command.current = (k) => {
          if (k === "线框")
            materials.forEach((m) => (m.wireframe = !m.wireframe));
          else if (k === "包围盒") bounds.visible = !bounds.visible;
          else if (k === "透视") display(false, new T.Vector3(1.7, 1.9, 3.2));
          else
            display(
              true,
              k === "顶部"
                ? new T.Vector3(0, 4, 0.0001)
                : k === "右侧"
                  ? new T.Vector3(4, 0.925, 0)
                  : new T.Vector3(0, 0.925, 4),
            );
        };
        set(
          tris +
            " 三角面 · XYZ " +
            box
              .getSize(new T.Vector3())
              .toArray()
              .map((n) => n.toFixed(3))
              .join(" × ") +
            " m",
        );
        loaded();
      },
      undefined,
      () => set("GLB 加载失败"),
    );
    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      controls.dispose();
      scene.traverse((o) => {
        if (o instanceof T.Mesh) {
          o.geometry.dispose();
          o.material.dispose();
        }
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [url]);
  return (
    <div>
      <div ref={host} />
      <p>{message}</p>
      <div className="line">
        {["透视", "正面", "右侧", "顶部", "线框", "包围盒"].map((k) => (
          <button key={k} onClick={() => command.current(k)}>
            {k}
          </button>
        ))}
      </div>
    </div>
  );
}
