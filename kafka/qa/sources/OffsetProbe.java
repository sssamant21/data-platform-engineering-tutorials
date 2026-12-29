package org.apache.kafka.connect.mirror;

import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.common.TopicPartition;
import java.util.OptionalLong;

// Test-only package access to Kafka 4.1.2. No network, log or consumer group changes.
public final class OffsetProbe extends OffsetSyncStore {
    @Override
    void backingStoreStart() {}

    private static void add(OffsetProbe store, TopicPartition tp, long index, long source, long target) {
        var sync = new OffsetSync(tp, source, target);
        store.handleRecord(new ConsumerRecord<>("syncs", 0, index, sync.recordKey(), sync.recordValue()));
    }

    private static void history(TopicPartition tp) {
        var store = new OffsetProbe();
        store.start(false);
        add(store, tp, 0, 100, 40);
        add(store, tp, 1, 104, 43);
        long[] sparse = {-1, 40, 41, 41, 41, 43, 44};
        for (int i = 0; i < sparse.length; i++) {
            if (store.translateDownstream("probe", tp, 99 + i).orElseThrow() != sparse[i])
                throw new AssertionError("Sparse sync selection at " + (99 + i));
        }
        for (int i = 0; i < 128; i++) add(store, tp, i + 2, 108 + 3L*i, 46 + 2L*i);
        // Use the retained mappings, since the store can discard older entries.
        for (int commit = 99; commit <= 490; commit++) {
            long best = -1, expected = -1;
            for (int i = 0; i < SYNCS_PER_PARTITION; i++) {
                var sync = store.syncFor(tp, i);
                long source = sync.upstreamOffset();
                if (source <= commit && source > best) {
                    best = source;
                    expected = sync.downstreamOffset() + (source == commit ? 0 : 1);
                }
            }
            if (store.translateDownstream("probe", tp, commit).orElseThrow() != expected)
                throw new AssertionError("Retained mapping at " + commit);
        }
        add(store, tp, 130, 103, 900);
        for (int i = 0; i < SYNCS_PER_PARTITION; i++) {
            var sync = store.syncFor(tp, i);
            if (sync.upstreamOffset() != 103 || sync.downstreamOffset() != 900)
                throw new AssertionError("Old sync survived upstream rewind");
        }
        if (store.translateDownstream("probe", tp, 102).orElseThrow() != -1
                || store.translateDownstream("probe", tp, 103).orElseThrow() != 900
                || store.translateDownstream("probe", tp, 104).orElseThrow() != 901)
            throw new AssertionError("Rewind translation");
    }

    public static void main(String[] args) {
        var tp = new TopicPartition("orders", 0);
        history(tp);
        for (int source = 100; source <= 106; source++) {
            var store = new OffsetProbe();
            var sync = new OffsetSync(tp, source, source - 60);
            if (store.translateDownstream("probe", tp, source).isPresent())
                throw new AssertionError("Incomplete initial read");
            store.start(false);
            if (store.translateDownstream("probe", tp, source).isPresent())
                throw new AssertionError("Missing sync");
            store.handleRecord(new ConsumerRecord<>("syncs", 0, 0L, sync.recordKey(), sync.recordValue()));
            for (int commit = 100; commit <= 106; commit++) {
                OptionalLong result = store.translateDownstream("probe", tp, commit);
                System.out.println(source + "," + commit + "," + result.orElseThrow());
            }
        }
    }
}
