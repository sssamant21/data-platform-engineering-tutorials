import org.apache.kafka.clients.producer.*;
import org.apache.kafka.common.serialization.StringSerializer;
import java.util.*;
import java.util.concurrent.*;

class Canary {
    static KafkaProducer<String,String> producer(String seed,String id,int linger) {
        Properties p=new Properties();
        p.put("bootstrap.servers",seed);
        p.put("client.id",id);
        p.put("linger.ms",linger);
        p.put("acks","all");
        p.put("enable.idempotence",true);
        p.put("max.block.ms",5000);
        return new KafkaProducer<>(p,new StringSerializer(),new StringSerializer());
    }
    static void until(long deadline) throws Exception {
        long delta=deadline-System.nanoTime();
        if(delta>0) TimeUnit.NANOSECONDS.sleep(delta);
    }
    public static void main(String[] args) throws Exception {
        try(var c=producer(args[0],"control",5)) {
            for(int w=0;w<4;w++) {
                int linger=w==1?20:5;
                try(var t=producer(args[0],"trial",linger)) {
                    var pair=List.of(c,t);
                    for(int j=0;j<2;j++) pair.get(j).send(new ProducerRecord<>("paired",j,null,"warm"+w)).get();
                    long[][] times=new long[2][1000];
                    long late=0;
                    System.out.println("BEGIN "+w);
                    long start=System.nanoTime();
                    for(int i=0;i<1000;i++) {
                        long due=start+300000000L*(i/5);
                        until(due);
                        late=Math.max(late,System.nanoTime()-due);
                        for(int j=0;j<2;j++) {
                            var rec=new ProducerRecord<String,String>("paired",j,null,j+"-"+w+"-"+i);
                            int n=i, side=j;
                            long sent=System.nanoTime();
                            pair.get(j).send(rec,(meta,e)->{
                                if(e==null) times[side][n]=System.nanoTime()-sent;
                            });
                        }
                    }
                    until(start+60000000000L);
                    for(var p:pair) p.flush();
                    for(long[] samples:times) {
                        Arrays.sort(samples);
                        if(samples[0]<=0) throw new AssertionError("incomplete window");
                    }
                    System.out.printf(Locale.ROOT,"END %d linger=%d p95ms=%.2f,%.2f maxStartDelayMs=%.2f%n",
                                      w,linger,times[0][949]/1e6,times[1][949]/1e6,late/1e6);
                }
            }
        }
        try(var p=producer(args[0],"checkout",500)) {
            p.send(new ProducerRecord<>("checkout","warm")).get();
            var result=p.send(new ProducerRecord<>("checkout","unique"));
            try {
                result.get(1,TimeUnit.MILLISECONDS);
                throw new AssertionError("expected short caller timeout");
            } catch(TimeoutException expected) {
                if(result.get(15,TimeUnit.SECONDS).offset()!=1) throw new AssertionError();
                System.out.println("069 caller timed out then same future acknowledged offset 1");
            }
            try {
                p.send(new ProducerRecord<>("nonexistent","missing")).get();
                throw new AssertionError();
            } catch(ExecutionException expected) {
                if(!(expected.getCause() instanceof org.apache.kafka.common.errors.TimeoutException))
                    throw expected;
                System.out.println("069 absent topic metadata timed out");
            }
        }
    }
}
