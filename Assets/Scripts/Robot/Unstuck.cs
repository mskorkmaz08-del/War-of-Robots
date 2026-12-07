using UnityEngine;

namespace RobotArena
{
    /// <summary>
    /// Keeps robots from getting wedged in the scenery. The new maps' villages are packed
    /// tight: a 20 m machine that hops onto a roof can drop its hull into the gap between two
    /// roofs, or squeeze between houses, and push against walls on every side with nowhere
    /// to step. When a robot is pressing to move, touching the scenery, and has barely moved
    /// for a second, this finds the nearest place it fits (ahead first, then over the
    /// obstacle, then to the sides and back), checks that the way there is clear and that
    /// there is ground under it, and carries the robot there in a short climbing hop. It
    /// never moves a robot into a building, through a wall, or past the map's edge walls.
    /// </summary>
    [RequireComponent(typeof(Rigidbody))]
    public class Unstuck : MonoBehaviour
    {
        Rigidbody rb;
        RobotCommands cmd;
        Locomotion loco;
        Damageable dmg;
        BoxCollider[] boxes;
        float feet;          // how far below the body the feet are (positive metres)
        float width;         // the hull's widest side

        float lastContact = -10f;
        string lastContactName = "";
        float nextDiag;
        // Why the last search found nowhere to go (testing readout).
        int failUp, failAcross, failFit, failRoof, failGround;
        float stuck, windowT, cooldown, lastTouchWindow = -10f;
        Vector3 windowStart;

        bool hopping;
        float hopT, hopDur;
        Vector3 hopFrom, hopDir;
        float hopLift, hopDist;

        /// <summary>Climb-outs this battle (for tests).</summary>
        public static int Count;

        const int Mask = Physics.DefaultRaycastLayers | (1 << 2);
        static readonly RaycastHit[] hits = new RaycastHit[32];
        static readonly Collider[] overlaps = new Collider[32];
        static readonly float[] Angles = { 0f, 30f, -30f, 60f, -60f, 90f, -90f, 135f, -135f, 180f };
        static readonly float[] AnglePenalty = { 0f, 1.5f, 1.5f, 4f, 4f, 7f, 7f, 11f, 11f, 13f };

        void Awake()
        {
            rb = GetComponent<Rigidbody>();
            cmd = GetComponent<RobotCommands>();
            loco = GetComponent<Locomotion>();
            dmg = GetComponent<Damageable>();
        }

        void Start()
        {
            boxes = GetComponents<BoxCollider>();
            if (boxes.Length == 0) { enabled = false; return; }
            Bounds b = boxes[0].bounds;
            foreach (var bx in boxes) b.Encapsulate(bx.bounds);
            width = Mathf.Max(b.size.x, b.size.z);
            var walker = loco as WalkerLocomotion;
            feet = rb.position.y - b.min.y + 2f;
            if (walker != null) feet = Mathf.Max(feet, walker.standHeight * transform.lossyScale.y);
        }

        void OnCollisionStay(Collision c)
        {
            // The scenery: static or kinematic things, not other robots or loose debris, and
            // not the map's invisible edge and cliff walls (those are meant to stop a robot).
            if (c.gameObject.layer == 2) return;
            var other = c.rigidbody;
            if (other != null && !other.isKinematic) return;
            lastContact = Time.time;
            if (PerfStats.On) lastContactName = c.gameObject.name;
        }

        void OnDisable()
        {
            if (hopping) EndHop();
        }

        void FixedUpdate()
        {
            float dt = Time.fixedDeltaTime;
            if (hopping) { StepHop(dt); return; }
            cooldown -= dt;
            if (rb.isKinematic || dmg == null || dmg.IsDead || Damageable.NetClient || cmd == null) { stuck = 0f; return; }

            Vector3 want = cmd.hasMove ? cmd.move : transform.forward * cmd.throttle;
            want.y = 0f;
            bool pressing = want.magnitude > 0.35f && (loco == null || loco.moveScale > 0.5f);
            bool touching = Time.time - lastContact < 0.4f;
            bool grounded = loco == null || loco.IsGrounded;
            // A walker turning round on the spot isn't stuck: only once its hips face the way it wants to go.
            Vector3 fwd = transform.forward;
            fwd.y = 0f;
            bool facing = !(loco is WalkerLocomotion) || !pressing || Vector3.Dot(fwd.normalized, want.normalized) > 0.6f;
            windowT += dt;
            if (windowT >= 0.3f)
            {
                Vector3 moved = rb.position - windowStart;
                moved.y = 0f;
                float along = pressing ? Vector3.Dot(moved, want.normalized) : 0f;
                // Under half a metre in 0.3 s while pushing into the scenery, or standing on it
                // (roofs with gaps between them) and getting nowhere: wedged.
                // Or held up in the air by something (resting on an edge it can't feel with its feet).
                bool hanging = !grounded && Mathf.Abs(rb.position.y - windowStart.y) < 0.15f;
                if (pressing && facing && (touching || grounded || hanging) && along < 0.5f) stuck += windowT;
                else stuck = Mathf.Max(0f, stuck - windowT * 2f);
                windowT = 0f;
                windowStart = rb.position;
                if (touching) lastTouchWindow = Time.time;
            }
            // Pressed against something: a second. Just not getting anywhere: a little longer.
            float need = Time.time - lastTouchWindow < 0.5f ? 1.0f : 1.6f;
            if (stuck >= need && cooldown <= 0f)
            {
                cooldown = 0.8f;
                if (TryEscape(want.normalized)) stuck = 0f;
                else if (PerfStats.On) Debug.Log("[unstuck] " + name + " found no way out: blocked going up " + failUp + ", across " + failAcross + ", no room " + failFit + ", under a roof " + failRoof + ", no ground " + failGround);
            }
            if (PerfStats.On && Time.time >= nextDiag && MatchManager.Instance != null && MatchManager.Instance.Player == dmg)
            {
                nextDiag = Time.time + 1f;
                Vector3 v = Compat.GetVelocity(rb);
                Debug.Log("[unstuck] player want " + want.magnitude.ToString("F2") + " pressing " + pressing + " touching " + touching + " (" + lastContactName + ") stuck " + stuck.ToString("F1")
                     + " grounded " + (loco != null && loco.IsGrounded) + " kinematic " + rb.isKinematic + " asleep " + rb.IsSleeping() + " " + ((loco as WalkerLocomotion)?.DebugState ?? "") + " speed " + new Vector2(v.x, v.z).magnitude.ToString("F1") + " at " + rb.position.ToString("F1"));
            }
        }

        bool TryEscape(Vector3 want)
        {
            float k = Mathf.Max(0.6f, width / 7f);
            float maxLift = Mathf.Min(16f, feet * 1.25f);
            // Every candidate, cheapest first: short moves ahead, then over, then around.
            const int NL = 9, ND = 4;
            int total = Angles.Length * NL * ND;
            var cost = new float[total];
            var order = new int[total];
            for (int a = 0; a < Angles.Length; a++)
            for (int l = 0; l < NL; l++)
            for (int d = 0; d < ND; d++)
            {
                int i = (a * NL + l) * ND + d;
                float lift = maxLift * l / (NL - 1);
                float dist = (2f + d * 2.5f) * k;
                cost[i] = dist * 0.6f + lift + AnglePenalty[a];
                order[i] = i;
            }
            System.Array.Sort(cost, order);
            Vector3 p0 = rb.position;
            failUp = failAcross = failFit = failRoof = failGround = 0;
            for (int c = 0; c < total; c++)
            {
                int i = order[c];
                int a = i / (NL * ND), l = (i / ND) % NL, d = i % ND;
                float lift = maxLift * l / (NL - 1);
                float dist = (2f + d * 2.5f) * k;
                Vector3 dir = Quaternion.Euler(0f, Angles[a], 0f) * want;
                if (!Clear(p0, Vector3.up, lift)) { failUp++; continue; }
                Vector3 p1 = p0 + Vector3.up * lift;
                if (!Clear(p1, dir, dist)) { failAcross++; continue; }
                Vector3 p2 = p1 + dir * dist;
                if (!Fits(p2)) { failFit++; continue; }
                // Not inside a building: nothing overhead, and ground (or a roof) below.
                if (Overhead(p2)) { failRoof++; continue; }
                if (!GroundProbe.Cast(p2, Vector3.down, feet + lift + 30f, rb, out _, true)) { failGround++; continue; }
                StartHop(dir, lift, dist);
                return true;
            }
            return false;
        }

        /// <summary>Whether every hull box can sweep from p along dir for dist without hitting the scenery
        /// (anything already touching may only be moved away from, never into).</summary>
        bool Clear(Vector3 p, Vector3 dir, float dist)
        {
            if (dist < 0.01f) return true;
            Vector3 delta = p - rb.position;
            foreach (var bx in boxes)
            {
                Vector3 c = bx.transform.TransformPoint(bx.center) + delta;
                Vector3 half = Vector3.Scale(bx.size, bx.transform.lossyScale) * 0.5f;
                half = new Vector3(Mathf.Max(0.2f, Mathf.Abs(half.x) - 0.25f), Mathf.Max(0.2f, Mathf.Abs(half.y) - 0.25f), Mathf.Max(0.2f, Mathf.Abs(half.z) - 0.25f));
                var rot = bx.transform.rotation;
                int n = Physics.BoxCastNonAlloc(c, half, dir, hits, rot, dist, Mask, QueryTriggerInteraction.Ignore);
                for (int h = 0; h < n; h++)
                {
                    var col = hits[h].collider;
                    if (Ignore(col)) continue;
                    if (hits[h].distance > 0f) return false;
                    // Already overlapping it: fine as long as we don't go deeper into it.
                    if (Physics.ComputePenetration(bx, c, rot, col, col.transform.position, col.transform.rotation, out Vector3 sep, out _)
                        && Vector3.Dot(sep, dir) < -0.2f) return false;
                }
            }
            return true;
        }

        bool Overhead(Vector3 p)
        {
            // From inside a building only the backs of its roof faces are overhead: count those too.
            bool back = Physics.queriesHitBackfaces;
            Physics.queriesHitBackfaces = true;
            int n = Physics.RaycastNonAlloc(p, Vector3.up, hits, 25f, Mask & ~(1 << 2), QueryTriggerInteraction.Ignore);
            Physics.queriesHitBackfaces = back;
            for (int h = 0; h < n; h++)
                if (!Ignore(hits[h].collider)) return true;
            return false;
        }

        bool Fits(Vector3 p)
        {
            Vector3 delta = p - rb.position;
            foreach (var bx in boxes)
            {
                Vector3 c = bx.transform.TransformPoint(bx.center) + delta;
                Vector3 half = Vector3.Scale(bx.size, bx.transform.lossyScale) * 0.5f;
                half = new Vector3(Mathf.Abs(half.x), Mathf.Abs(half.y), Mathf.Abs(half.z)) * 0.98f;
                int n = Physics.OverlapBoxNonAlloc(c, half, overlaps, bx.transform.rotation, Mask, QueryTriggerInteraction.Ignore);
                for (int h = 0; h < n; h++)
                    if (!Ignore(overlaps[h])) return false;
            }
            return true;
        }

        bool Ignore(Collider col)
        {
            if (col == null) return true;
            var b = col.attachedRigidbody;
            if (b == rb) return true;
            // Loose pieces (debris, blown-off parts) get pushed aside anyway.
            return b != null && !b.isKinematic && b.mass < 5000f;
        }

        void StartHop(Vector3 dir, float lift, float dist)
        {
            hopping = true;
            hopT = 0f;
            hopDur = Mathf.Clamp(0.3f + 0.035f * (lift + dist), 0.35f, 0.9f);
            hopFrom = rb.position;
            hopDir = dir;
            hopLift = lift;
            hopDist = dist;
            rb.isKinematic = true;
            Count++;
            Debug.Log("[unstuck] " + name + " climbs out at " + hopFrom.ToString("F0") + ": up " + lift.ToString("F1") + " m, " + dist.ToString("F1") + " m toward " + dir.ToString("F2"));
        }

        void StepHop(float dt)
        {
            if (dmg != null && dmg.IsDead) { EndHop(); return; }
            hopT += dt;
            float t = Mathf.Clamp01(hopT / hopDur);
            // Up first (the legs pull it over the edge), then across.
            float up = 1f - (1f - Mathf.Clamp01(t / 0.55f)) * (1f - Mathf.Clamp01(t / 0.55f));
            float across = Mathf.SmoothStep(0f, 1f, Mathf.Clamp01((t - 0.3f) / 0.7f));
            rb.MovePosition(hopFrom + Vector3.up * hopLift * up + hopDir * hopDist * across);
            if (t >= 1f) EndHop();
        }

        void EndHop()
        {
            hopping = false;
            rb.isKinematic = false;
            Compat.SetVelocity(rb, hopDir * Mathf.Min(4f, hopDist / Mathf.Max(hopDur, 0.1f)));
            stuck = 0f;
            windowT = 0f;
            windowStart = rb.position;
            cooldown = 1.2f;
        }
    }
}
