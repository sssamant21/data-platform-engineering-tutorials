import java.util.Map;
import org.apache.kafka.clients.consumer.ConsumerConfig;
class FetchDefaults {
  public static void main(String[] args) {
    var d=ConsumerConfig.configDef().defaultValues();
    var expected=Map.of("fetch.min.bytes",1, "fetch.max.wait.ms",500,
            "max.partition.fetch.bytes",1048576, "fetch.max.bytes",52428800,
            "max.poll.records",500, "max.poll.interval.ms",300000);
    expected.forEach((name,value)-> {
        if(!value.equals(d.get(name))) throw new AssertionError(name+" "+d.get(name));
        System.out.println(name+"="+value);
    });
  }
}
