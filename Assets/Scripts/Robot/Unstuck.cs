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
        float lastBlocked = -10f;   // last pushed against another robot or a map-edge wall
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

        // The escape search: every candidate (direction x lift x distance), cheapest first. The
        // order depends only on the robot's size, so it is worked out once; a search is then
        // spread over a few physics steps (a wedged robot used to fire thousands of box queries
        // in one step), and the "can it go straight up this far" answers are kept per search.
        const int NL = 9, ND = 4;
        const int PerStep = 120;
        int[] order;
        float k, maxLift;
        bool searching;
        int searchAt;
        Vector3 searchFrom, searchWant;
        readonly sbyte[] upOk = new sbyte[NL];   // 0 not tried, 1 clear, -1 blocked

        /// <summary>?unstuck=old: the old stuck test (no knock-down/landing/robot-push exceptions, fixed threshold).</summary>
        static int oldRules = -1;
        static bool OldRules
        {
            get
            {
                if (oldRules < 0) oldRules = PerfStats.Param("unstuck") == "old" ? 1 : 0;
                return oldRules == 1;
            }
        }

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

            k = Mathf.Max(0.6f, width / 7f);
            maxLift = Mathf.Min(16f, feet * 1.25f);
            int total = Angles.Length * NL * ND;
            var cost = new float[total];
            order = new int[total];
            for (int a = 0; a < Angles.Length; a++)
            for (int l = 0; l < NL; l++)
            for (int d = 0; d < ND; d++)
            {
                int i = (a * NL + l) * ND + d;
                cost[i] = Dist(d) * 0.6f + Lift(l) + AnglePenalty[a];
                order[i] = i;
            }
            System.Array.Sort(cost, order);
        }

        float Lift(int l) => maxLift * l / (NL - 1);
        float Dist(int d) => (2f + d * 2.5f) * k;

        void OnCollisionStay(Collision c)
        {
            // The scenery: static or kinematic things, not other robots or loose debris, and
            // not the map's invisible edge and cliff walls (those are meant to stop a robot).
            var other = c.rigidbody;
            // Leaning on another robot or an edge wall: being held up there is not being wedged.
            if (c.gameObject.layer == 2 || (other != null && !other.isKinematic && other.mass >= 5000f)) lastBlocked = Time.time;
            if (c.gameObject.layer == 2) return;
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
            if (rb.isKinematic || dmg == null || dmg.IsDead || Damageable.NetClient || cmd == null) { stuck = 0f; searching = false; return; }
            var walkerLoco = loco as WalkerLocomotion;
            // Falling down, getting up, landing, crouching to jump: it isn't trying to walk yet.
            if (walkerLoco != null && walkerLoco.Busy && !OldRules)
            {
                stuck = 0f; windowT = 0f; windowStart = rb.position; searching = false;
                return;
            }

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
                // Under a quarter of the speed it is trying to go (at most half a metre in 0.3 s)
                // while pushing into the scenery, or standing on it (roofs with gaps between them)
                // and getting nowhere: wedged. A slow climb up a steep hill is not.
                // Or held up in the air by something (resting on an edge it can't feel with its feet).
                float need = 0.5f;
                if (walkerLoco != null && !OldRules) need = Mathf.Clamp(0.25f * walkerLoco.ExpectedSpeed * windowT, 0.15f, 0.5f);
                bool hanging = !grounded && Mathf.Abs(rb.position.y - windowStart.y) < 0.15f;
                // Shoving another robot or held by an edge wall, and touching no scenery: blocked, not wedged.
                bool blockedOnly = !OldRules && !touching && Time.time - lastBlocked < 0.4f;
                if (pressing && facing && (touching || grounded || hanging) && along < need && !blockedOnly) stuck += windowT;
                else stuck = Mathf.Max(0f, stuck - windowT * 2f);
                windowT = 0f;
                windowStart = rb.position;
                if (touching) lastTouchWindow = Time.time;
            }
            // Pressed against something: a second. Just not getting anywhere: a little longer.
            float needTime = Time.time - lastTouchWindow < 0.5f ? 1.0f : 1.6f;
            if (searching)
            {
                // Moved on its own since the search began, or let go of the stick: start over later.
                if (!pressing || (rb.position - searchFrom).sqrMagnitude > 0.09f) searching = false;
                else ContinueSearch();
            }
            else if (stuck >= needTime && cooldown <= 0f)
            {
                cooldown = 0.8f;
                BeginSearch(want.normalized);
            }
            if (PerfStats.On && Time.time >= nextDiag && MatchManager.Instance != null && MatchManager.Instance.Player == dmg)
            {
                nextDiag = Time.time + 1f;
                Vector3 v = Compat.GetVelocity(rb);
                Debug.Log("[unstuck] player want " + want.magnitude.ToString("F2") + " pressing " + pressing + " touching " + touching + " (" + lastContactName + ") stuck " + stuck.ToString("F1")
                     + " grounded " + (loco != null && loco.IsGrounded) + " kinematic " + rb.isKinematic + " asleep " + rb.IsSleeping() + " " + ((loco as WalkerLocomotion)?.DebugState ?? "") + " speed " + new Vector2(v.x, v.z).magnitude.ToString("F1") + " at " + rb.position.ToString("F1"));
            }
        }

        void BeginSearch(Vector3 want)
        {
            searching = true;
            searchAt = 0;
            searchFrom = rb.position;
            searchWant = want;
            for (int l = 0; l < NL; l++) upOk[l] = 0;
            failUp = failAcross = failFit = failRoof = failGround = 0;
            ContinueSearch();
        }

        /// <summary>Tries the next batch of candidates (cheapest first) and climbs out at the first that works.</summary>
        void ContinueSearch()
        {
            Vector3 p0 = searchFrom;
            int stop = Mathf.Min(order.Length, searchAt + PerStep);
            for (; searchAt < stop; searchAt++)
            {
                int i = order[searchAt];
                int a = i / (NL * ND), l = (i / ND) % NL, d = i % ND;
                float lift = Lift(l);
                float dist = Dist(d);
                if (upOk[l] == 0) upOk[l] = (sbyte)(Clear(p0, Vector3.up, lift) ? 1 : -1);
                if (upOk[l] < 0) { failUp++; continue; }
                Vector3 dir = Quaternion.Euler(0f, Angles[a], 0f) * searchWant;
                Vector3 p1 = p0 + Vector3.up * lift;
                if (!Clear(p1, dir, dist)) { failAcross++; continue; }
                Vector3 p2 = p1 + dir * dist;
                if (!Fits(p2)) { failFit++; continue; }
                // Not inside a building: nothing overhead, and ground (or a roof) below.
                if (Overhead(p2)) { failRoof++; continue; }
                if (!GroundProbe.Cast(p2, Vector3.down, feet + lift + 30f, rb, out _, true)) { failGround++; continue; }
                searching = false;
                stuck = 0f;
                StartHop(dir, lift, dist);
                return;
            }
            if (searchAt >= order.Length)
            {
                searching = false;
                if (PerfStats.On) Debug.Log("[unstuck] " + name + " found no way out: blocked going up " + failUp + ", across " + failAcross + ", no room " + failFit + ", under a roof " + failRoof + ", no ground " + failGround);
            }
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
            // A climb, not a levitation: longer the further up and over it goes (a 16 m climb used
            // to take under a second, about 30 m/s straight up). ?unstuck=old: the old timing.
            hopDur = OldRules ? Mathf.Clamp(0.3f + 0.035f * (lift + dist), 0.35f, 0.9f)
                              : Mathf.Clamp(0.3f + 0.2f * Mathf.Sqrt(lift + dist), 0.45f, 1.6f);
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
