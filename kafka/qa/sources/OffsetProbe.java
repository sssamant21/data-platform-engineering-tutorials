package org.apache.kafka.connect.mirror;

import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.apache.kafka.common.TopicPartition;
import java.util.OptionalLong;

// Test-only package access to Kafka 4.1.2. No network, log or consumer group changes.
public final class OffsetProbe extends OffsetSyncStore {
    @Override
    void backingStoreStart() {}

    public static void main(String[] args) {
        var tp = new TopicPartition("orders", 0);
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
