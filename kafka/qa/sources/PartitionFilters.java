package org.apache.kafka.tools;

import java.util.List;
import org.apache.kafka.clients.admin.Config;
import org.apache.kafka.clients.admin.ConfigEntry;
import org.apache.kafka.common.Node;
import org.apache.kafka.common.TopicPartitionInfo;

// Package-local Kafka 4.1.2 CLI predicates, no broker connection.
public class PartitionFilters {
    public static void main(String[] args) {
        var nodes = List.of(new Node(10, "localhost", 1), new Node(11, "localhost", 2),
                            new Node(12, "localhost", 3));
        var config = new Config(List.of(new ConfigEntry("min.insync.replicas", "2")));
        for (boolean leader : List.of(false, true)) {
            for (int size = leader ? 1 : 0; size <= 3; size++) {
                var info = new TopicPartitionInfo(0, leader ? nodes.get(0) : null,
                                                  nodes, nodes.subList(0, size));
                var partition = new TopicCommand.PartitionDescription("orders", info, config, false, null);
                boolean under = partition.isUnderMinIsr();
                boolean at = partition.isAtMinIsrPartitions();
                if (under != (!leader || size < 2) || at != (size == 2)) {
                    throw new AssertionError("Unexpected CLI filter result");
                }
                System.out.printf("leader=%b ISR=%d under=%b at=%b%n", leader, size, under, at);
            }
        }
    }
}
