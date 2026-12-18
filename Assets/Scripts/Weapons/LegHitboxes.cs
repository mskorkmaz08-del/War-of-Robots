using System.Collections.Generic;
using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Shell hit capsules on a walker's thighs and shins. The hull's armour boxes stop well
    /// above the feet, so shots used to pass through the legs and hit the ground behind
    /// them. These capsules are triggers on a layer that collides with nothing, so they
    /// add no weight, never push or snag on anything and fire no trigger events; only the
    /// shot ray casts (Gunnery.Cast) look for them. They ride on the leg bones the IK
    /// already moves, so they cost nothing to animate.
    /// </summary>
    public static class LegHitboxes
    {
        /// <summary>Unnamed user layer kept for leg hit capsules. Nothing else uses it.</summary>
        public const int Layer = 28;

        static bool layerReady;

        /// <summary>The leg layer collides with no layer at all (physics only sees it in queries).</summary>
        static void SetupLayer()
        {
            if (layerReady) return;
            layerReady = true;
            for (int i = 0; i < 32; i++) Physics.IgnoreLayerCollision(Layer, i, true);
        }

        /// <summary>?leghit=0 turns leg hitboxes off (A/B testing).</summary>
        public static bool Enabled => enabled ??= PerfStats.Param("leghit") != "0";
        static bool? enabled;

        public static void Add(WalkerLocomotion walker)
        {
            if (walker == null || walker.legs == null || !Enabled) return;
            SetupLayer();
            var rb = walker.GetComponent<Rigidbody>();
            // Keep the body's mass properties exactly as they were, however Unity counts triggers.
            Vector3 com = Vector3.zero, inertia = Vector3.zero;
            Quaternion inertiaRot = Quaternion.identity;
            if (rb != null)
            {
                com = rb.centerOfMass;
                inertia = rb.inertiaTensor;
                inertiaRot = rb.inertiaTensorRotation;
            }

            var joints = new HashSet<Transform>();
            foreach (var leg in walker.legs)
            {
                if (leg == null) continue;
                foreach (var t in new[] { leg.hip, leg.thigh, leg.knee, leg.shin, leg.foot, leg.hock, leg.meta })
                    if (t != null) joints.Add(t);
            }
            int added = 0;
            foreach (var leg in walker.legs)
            {
                if (leg == null) continue;
                added += Capsule(leg.thigh, joints, walker.thighLength) ? 1 : 0;
                added += Capsule(leg.shin, joints, walker.shinLength) ? 1 : 0;
                if (leg.meta != null) added += Capsule(leg.meta, joints, walker.shinLength) ? 1 : 0;
            }

            if (rb != null && added > 0)
            {
                rb.centerOfMass = com;
                rb.inertiaTensor = inertia;
                rb.inertiaTensorRotation = inertiaRot;
            }
        }

        /// <summary>
        /// A capsule along the segment (the IK points each segment's local Z from joint to
        /// joint), sized from the segment's own meshes so it matches what the player sees.
        /// </summary>
        static bool Capsule(Transform seg, HashSet<Transform> joints, float fallbackLength)
        {
            if (seg == null) return false;
            Bounds b = default;
            bool any = false;
            foreach (var mf in seg.GetComponentsInChildren<MeshFilter>(true))
            {
                if (mf.sharedMesh == null || OwnedByOtherJoint(mf.transform, seg, joints)) continue;
                Bounds mb = mf.sharedMesh.bounds;
                Matrix4x4 m = seg.worldToLocalMatrix * mf.transform.localToWorldMatrix;
                Vector3 c = mb.center, e = mb.extents;
                for (int i = 0; i < 8; i++)
                {
                    Vector3 corner = c + new Vector3((i & 1) == 0 ? -e.x : e.x, (i & 2) == 0 ? -e.y : e.y, (i & 4) == 0 ? -e.z : e.z);
                    Vector3 p = m.MultiplyPoint3x4(corner);
                    if (!any) { b = new Bounds(p, Vector3.zero); any = true; }
                    else b.Encapsulate(p);
                }
            }
            Vector3 scale = seg.lossyScale;
            float sz = Mathf.Max(0.01f, Mathf.Abs(scale.z));
            float length, radius;
            Vector3 center;
            if (any && b.size.z > 0.5f)
            {
                center = b.center;
                length = b.size.z;
                // Thinner than the mesh's box: a capsule fills the corners a round limb doesn't.
                radius = Mathf.Clamp(0.42f * (b.size.x + b.size.y) * 0.5f, 0.35f / sz, length * 0.35f);
            }
            else
            {
                center = Vector3.zero;
                length = fallbackLength / sz;
                radius = Mathf.Max(0.35f, fallbackLength * 0.14f) / sz;
            }

            var go = new GameObject("LegHit");
            go.layer = Layer;
            go.transform.SetParent(seg, false);
            var cap = go.AddComponent<CapsuleCollider>();
            cap.isTrigger = true;
            cap.direction = 2;
            cap.center = center;
            cap.radius = radius;
            cap.height = Mathf.Max(length, radius * 2f);
            return true;
        }

        static bool OwnedByOtherJoint(Transform t, Transform seg, HashSet<Transform> joints)
        {
            for (var p = t; p != null && p != seg; p = p.parent)
                if (joints.Contains(p)) return true;
            return false;
        }
    }
}
